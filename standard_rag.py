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

def build_standard_index(g, db_path="./chroma_standard"):
    # Initialize Chroma
    chroma_client = chromadb.PersistentClient(path=db_path)
    try:
        chroma_client.delete_collection("standard_rag")
    except:
        pass
    collection = chroma_client.create_collection("standard_rag")
    
    documents = []
    ids = []
    metadatas = []
    
    # 1. Index Products
    print("Indexing Products...")
    for s, p, o in g.triples((None, RDF.type, AW.Product)):
        label = g.value(s, RDFS.label)
        color = g.value(s, AW.color)
        size = g.value(s, AW.size)
        price = g.value(s, AW.listPrice)
        doc_text = f"Product: {label}. Color: {color}. Size: {size}. Price: {price}."
        documents.append(doc_text)
        ids.append(str(s))
        metadatas.append({"uri": str(s), "type": "product"})
        
    # 2. Index Categories
    print("Indexing Categories...")
    for s, p, o in g.triples((None, RDF.type, AW.ProductCategory)):
        label = g.value(s, RDFS.label)
        doc_text = f"Category: {label}."
        documents.append(doc_text)
        ids.append(str(s))
        metadatas.append({"uri": str(s), "type": "category"})

    # 3. Index Subcategories
    print("Indexing Subcategories...")
    for s, p, o in g.triples((None, RDF.type, AW.ProductSubcategory)):
        label = g.value(s, RDFS.label)
        parent = g.value(s, AW.belongsToCategory)
        parent_label = g.value(parent, RDFS.label) if parent else "Unknown"
        doc_text = f"Subcategory: {label}. Belongs to Category: {parent_label}."
        documents.append(doc_text)
        ids.append(str(s))
        metadatas.append({"uri": str(s), "type": "subcategory"})

    # 4. Index BOM (as text relations)
    print("Indexing BOM relations...")
    for s, p, o in g.triples((None, RDF.type, AW.BillOfMaterials)):
        assembly = g.value(s, AW.hasAssembly)
        component = g.value(s, AW.hasComponent)
        assembly_label = g.value(assembly, RDFS.label) if assembly else "Unknown"
        component_label = g.value(component, RDFS.label) if component else "Unknown"
        doc_text = f"BOM Relation: {assembly_label} contains component {component_label}."
        documents.append(doc_text)
        ids.append(str(s))
        metadatas.append({"uri": str(s), "type": "bom"})
        
    # Add to collection
    embeddings = MODEL.encode(documents).tolist()
    collection.add(
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
        ids=ids
    )
    print(f"Indexed {len(documents)} total entities in Standard RAG.")
    return collection

def query_standard_rag(query, collection):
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
            {"role": "system", "content": "You are a helpful assistant answering questions about AdventureWorks products using the provided context."},
            {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {query}"}
        ],
        temperature=0
    )
    
    return response.choices[0].message.content, context

if __name__ == "__main__":
    kg_path = os.path.join("output", "aw-kg.ttl")
    if os.path.exists(kg_path):
        graph = load_kg(kg_path)
        coll = build_standard_index(graph)
        answer, ctx = query_standard_rag("What are the components of product 2072?", coll)
        print("Answer:", answer)
    else:
        print(f"KG file not found at {kg_path}")
