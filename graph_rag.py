import os
import requests
import json
from rdflib import Namespace
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# Namespaces
AW = Namespace("http://adventureworks.com/ontology#")
AWD = Namespace("http://adventureworks.com/data/")

GRAPHDB_URL = "http://localhost:7200"
REPOSITORY = "Adventure_works"

def run_sparql(query):
    endpoint = f"{GRAPHDB_URL}/repositories/{REPOSITORY}"
    resp = requests.get(
        endpoint,
        params={"query": query},
        headers={"Accept": "application/sparql-results+json"},
        timeout=30
    )
    if resp.status_code == 200:
        return resp.json()["results"]["bindings"]
    return []

def find_entity_by_name(name, entity_type=None):
    """
    Finds candidates by name, optionally filtering by type.
    entity_type expected in short form: Product, ProductCategory, ProductSubcategory
    """
    # 1. Try exact label match first
    type_filter = f"?entity a aw:{entity_type} ." if entity_type else ""
    exact_query = f"""
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    PREFIX aw: <http://adventureworks.com/ontology#>
    SELECT ?entity ?label WHERE {{
        ?entity rdfs:label "{name}" .
        {type_filter}
    }} LIMIT 1
    """
    exact = run_sparql(exact_query)
    if exact:
        return exact

    # 2. Fall back to fuzzy CONTAINS
    words = [w for w in name.replace(",", "").split() if len(w) > 2]
    if not words:
        return []
    
    filter_clauses = " || ".join(
        f'CONTAINS(LCASE(?label), "{w.lower()}")'
        for w in words[:3]
    )
    
    query = f"""
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    PREFIX aw: <http://adventureworks.com/ontology#>
    SELECT ?entity ?label WHERE {{
        ?entity rdfs:label ?label .
        {type_filter}
        FILTER({filter_clauses})
    }} LIMIT 5
    """
    return run_sparql(query)

def get_subgraph_context(entity_uri):
    query = f"""
    PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
    PREFIX aw: <http://adventureworks.com/ontology#>
    SELECT DISTINCT ?s ?p ?o ?s_label ?o_label
    WHERE {{
        {{
            <{entity_uri}> ?p ?o .
            BIND(<{entity_uri}> AS ?s)
            OPTIONAL {{ ?o rdfs:label ?o_label }}
            OPTIONAL {{ ?s rdfs:label ?s_label }}
        }} UNION {{
            ?s ?p <{entity_uri}> .
            BIND(<{entity_uri}> AS ?o)
            OPTIONAL {{ ?s rdfs:label ?s_label }}
            OPTIONAL {{ ?o rdfs:label ?o_label }}
        }} UNION {{
            # BOM Bridge: If I am an assembly, find my components
            ?bom aw:hasAssembly <{entity_uri}> .
            ?bom aw:hasComponent ?comp .
            BIND(<{entity_uri}> AS ?s)
            BIND(aw:hasComponent AS ?p)
            BIND(?comp AS ?o)
            OPTIONAL {{ ?comp rdfs:label ?o_label }}
            OPTIONAL {{ <{entity_uri}> rdfs:label ?s_label }}
        }} UNION {{
            # BOM Bridge: If I am a component, find what I belong to
            ?bom aw:hasComponent <{entity_uri}> .
            ?bom aw:hasAssembly ?assembly .
            BIND(?assembly AS ?s)
            BIND(aw:hasComponent AS ?p)
            BIND(<{entity_uri}> AS ?o)
            OPTIONAL {{ ?assembly rdfs:label ?s_label }}
            OPTIONAL {{ <{entity_uri}> rdfs:label ?o_label }}
        }}
    }} LIMIT 50
    """
    return run_sparql(query)

def query_graph_rag(user_query):
    # 1. Type-aware extraction
    extraction_prompt = f"""
    Extract the main entity name and type from this query.
    Type must be one of: Product, ProductCategory, ProductSubcategory.
    Return ONLY JSON: {{"name": "...", "type": "..."}}
    Query: {user_query}
    """
    extract_resp = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": extraction_prompt}],
        response_format={ "type": "json_object" },
        temperature=0
    )
    extraction = json.loads(extract_resp.choices[0].message.content)
    print(f"Extracted: {extraction}")

    # 2. Find internal URI with candidates
    candidates = find_entity_by_name(extraction["name"], extraction["type"])
    if not candidates:
        # Fallback without type filter if no hits
        candidates = find_entity_by_name(extraction["name"])
        
    if not candidates:
        return "I couldn't find a matching entity in the Knowledge Graph.", "NoneFound"
    
    # 3. LLM Reranking of candidates (Index-based)
    if len(candidates) == 1:
        selected_uri = candidates[0]['entity']['value']
    else:
        candidate_list = "\n".join([f"{i+1}. {c['label']['value']}" for i, c in enumerate(candidates)])
        rerank_prompt = f"""
        Which candidate best matches this query? 
        Return ONLY a single digit (1 to {len(candidates)}).
        Query: {user_query}
        Candidates:
        {candidate_list}
        """
        rerank_resp = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": rerank_prompt}],
            temperature=0
        )
        try:
            content = rerank_resp.choices[0].message.content.strip()
            # Extract first digit found in case LLM adds extra text
            import re
            match = re.search(r'\d+', content)
            idx = int(match.group()) - 1 if match else 0
            idx = max(0, min(idx, len(candidates) - 1))
        except:
            idx = 0
        selected_uri = candidates[idx]["entity"]["value"]
    
    print(f"Selected URI: {selected_uri}")

    # 4. Get Subgraph Context
    triples = get_subgraph_context(selected_uri)
    context_lines = []
    for t in triples:
        s_val = t.get("s_label", {}).get("value") or t["s"]["value"].split("/")[-1]
        p_val = t["p"]["value"].split("#")[-1]
        o_val = t.get("o_label", {}).get("value") or t["o"]["value"].split("/")[-1]
        
        # Skip numeric noise (BOM IDs, Subcategory IDs)
        # Note: We keep prices/sizes if they are objects of specific predicates
        if s_val.replace(".", "").isdigit():
            if p_val not in ["listPrice", "size", "standardCost"]:
                continue
        if o_val.replace(".", "").isdigit():
            if p_val not in ["listPrice", "size", "standardCost"]:
                continue

        # Human-friendly conversion
        if p_val == "hasComponent":
            context_lines.append(f"{s_val} requires component {o_val}.")
        elif p_val == "hasAssembly":
            # Skip assembly links to avoid redundant numeric BOM record noise
            continue
        elif p_val == "belongsToSubcategory":
            context_lines.append(f"{s_val} belongs to the {o_val} subcategory.")
        elif p_val == "belongsToCategory":
            context_lines.append(f"{s_val} belongs to the {o_val} category.")
        elif p_val == "listPrice":
            context_lines.append(f"The list price of {s_val} is {o_val}.")
        elif p_val == "color":
            context_lines.append(f"The color of {s_val} is {o_val}.")
        elif p_val == "size":
            context_lines.append(f"The size of {s_val} is {o_val}.")
        else:
            context_lines.append(f"{s_val} {p_val} {o_val}.")
    
    graph_context = "\n".join(context_lines)
    
    # 5. Generate Final Answer
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": "You are a Graph RAG assistant. Answer exactly using the provided subgraph context sentences."},
            {"role": "user", "content": f"Graph Context:\n{graph_context}\n\nQuestion: {user_query}"}
        ],
        temperature=0
    )
    
    return response.choices[0].message.content, graph_context

if __name__ == "__main__":
    answer, ctx = query_graph_rag("What subcategories are in the Bikes category?")
    print("Answer:", answer)
