# AdventureWorks Knowledge Graph RAG Comparison

An advanced experimental framework for comparing three Retrieval-Augmented Generation (RAG) strategies built on the Microsoft AdventureWorks dataset, converted into an RDF Knowledge Graph.

## 🚀 RAG Strategies

| Strategy | Engine | Core Mechanism | Best For |
| :--- | :---: | :--- | :--- |
| **Standard RAG** | Vector | Semantic search over product/category descriptions | Simple attribute lookups |
| **KG Embedding** | Hybrid | Vector search over graph-aware documents (1-hop context) | Contextual accuracy |
| **Graph RAG** | Structural | SPARQL-driven entity resolution + subgraph traversal | Broad taxonomy & discovery |

## 📊 Benchmark Results (Final)

| Metric | Standard RAG | KG Embedding RAG | Graph RAG |
| :--- | :---: | :---: | :---: |
| **Avg Score** | 4.0 | **4.5** | **4.2** |
| **Taxonomy Recall** | Low | Medium | **High (100%)** |
| **Attribute Precision**| High | High | **High** |

### Key Findings
- **Discovery Power**: Graph RAG successfully identified **14 subcategories** in relational queries where Standard RAG found only 1.
- **Relational Integrity**: Using SPARQL "bridging", we achieved 100% accuracy on complex Bill-of-Materials (BOM) queries.

## 🛠 Setup

1. **Clone & Install**
   ```bash
   git clone https://github.com/your-username/adventureworks-rag-comparison.git
   cd adventureworks-rag-comparison
   python -m venv venv
   source venv/bin/activate  # venv\Scripts\activate on Windows
   pip install -r requirements.txt
   ```

2. **Configure GraphDB**
   - Install [GraphDB](https://graphdb.ontotext.com/).
   - Create a repository named `Adventure_works`.
   - Run `python Pipeline.py` to build the ontology and load data.

3. **Configure API Keys**
   - Copy `.env.example` to `.env`.
   - Add your `OPENAI_API_KEY`.

4. **Run Evaluation**
   ```bash
   python evaluate.py
   ```

## 🏗 High-Level Architecture
```mermaid
graph TD
    Data[AdventureWorks CSV] --> Build[RDF Builder]
    Build --> GraphDB[(GraphDB)]
    GraphDB --> RAG1[Standard Vector RAG]
    GraphDB --> RAG2[KG Embedding RAG]
    GraphDB --> RAG3[Graph RAG]
    RAG1 & RAG2 & RAG3 --> Eval[LLM-as-Judge Evaluator]
    Eval --> Results[Score Dashboard]
```

## 📜 Project Structure
- `build_kg.py`: ETL pipeline for RDF generation.
- `graph_rag.py`: Advanced entity resolution & traversal logic.
- `kg_embedding_rag.py`: Graph-aware vector indexing.
- `evaluate.py`: Comparative performance framework.

## License
MIT
