import os
import rdflib
import chromadb
from sentence_transformers import SentenceTransformer
from rdflib import Namespace, RDF, RDFS
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# Namespaces
AW = Namespace("http://adventureworks.com/ontology#")
AWD = Namespace("http://adventureworks.com/data/")

# Singleton Model
MODEL = SentenceTransformer('all-MiniLM-L6-v2')

def load_kg(path):
    g = rdflib.Graph()
    g.parse(path, format="turtle")
    return g

def build_kg_embedding_index(g, db_path="./chroma_kg_emb"):
    chroma_client = chromadb.PersistentClient(path=db_path)
    try:
        chroma_client.delete_collection("kg_embedding_rag")
    except:
        pass
    collection = chroma_client.create_collection("kg_embedding_rag")
    
    documents = []
    ids = []
    metadatas = []
    
    # 1. Index Products with graph-aware context
    print("Indexing Products with Context...")
    for s, p, o in g.triples((None, RDF.type, AW.Product)):
        label = g.value(s, RDFS.label)
        color = g.value(s, AW.color)
        size = g.value(s, AW.size)
        price = g.value(s, AW.listPrice)
        
        # Get category/subcategory label
        subcat = g.value(s, AW.belongsToSubcategory)
        subcat_label = g.value(subcat, RDFS.label) if subcat else "None"
        
        # Get BOM info
        components = []
        for bom, _, _ in g.triples((None, AW.hasAssembly, s)):
            comp = g.value(bom, AW.hasComponent)
            comp_label = g.value(comp, RDFS.label) if comp else "Unknown"
            components.append(f"{comp_label}")
        
        comp_str = ", ".join(components) if components else "None"
        
        doc_text = (
            f"Product: {label}. Color: {color}. Size: {size}. Price: {price}. "
            f"Subcategory: {subcat_label}. "
            f"Components in BOM: {comp_str}."
        )
        
        documents.append(doc_text)
        ids.append(str(s))
        metadatas.append({"uri": str(s), "type": "product_with_context"})
        
    # 2. Index Categories & Subcategories
    print("Indexing Taxonomy...")
    for s, p, o in g.triples((None, RDF.type, AW.ProductCategory)):
        label = g.value(s, RDFS.label)
        documents.append(f"Category: {label}.")
        ids.append(str(s))
        metadatas.append({"uri": str(s), "type": "category"})

    for s, p, o in g.triples((None, RDF.type, AW.ProductSubcategory)):
        label = g.value(s, RDFS.label)
        parent = g.value(s, AW.belongsToCategory)
        parent_label = g.value(parent, RDFS.label) if parent else "Unknown"
        documents.append(f"Subcategory: {label}. Belongs to Category: {parent_label}.")
        ids.append(str(s))
        metadatas.append({"uri": str(s), "type": "subcategory"})

    # Add to collection
    embeddings = MODEL.encode(documents).tolist()
    collection.add(
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
        ids=ids
    )
    print(f"Indexed {len(documents)} total entities in KG Embedding RAG.")
    return collection

def query_kg_embedding_rag(query, collection):
    query_embedding = MODEL.encode([query]).tolist()
    
    results = collection.query(
        query_embeddings=query_embedding,
        n_results=5
    )
    
    context = "\n".join([str(doc) for doc in results["documents"][0]])
    
    # LLM Generation
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": "Answer the question based on the provided graph-aware context."},
            {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {query}"}
        ],
        temperature=0
    )
    
    return response.choices[0].message.content, context

if __name__ == "__main__":
    kg_path = os.path.join("output", "aw-kg.ttl")
    if os.path.exists(kg_path):
        graph = load_kg(kg_path)
        coll = build_kg_embedding_index(graph)
        answer, ctx = query_kg_embedding_rag("What are the components of product 2072?", coll)
        print("Answer:", answer)
    else:
        print(f"KG file not found at {kg_path}")
