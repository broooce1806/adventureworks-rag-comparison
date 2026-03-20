import json
import os
from openai import OpenAI
from dotenv import load_dotenv

# Standard RAG
from standard_rag import query_standard_rag, build_standard_index, load_kg
# KG Embedding RAG
from kg_embedding_rag import query_kg_embedding_rag, build_kg_embedding_index
# Graph RAG
from graph_rag import query_graph_rag

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def score_answer(question, answer, expected):
    prompt = f"""
    Score the following RAG answer against the expected answer for the given question.
    Only output the score (a single integer from 1 to 5).
    
    Question: {question}
    Expected Answer: {expected}
    Generated Answer: {answer}
    
    Score (1-5):
    """
    try:
        resp = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )
        score_text = resp.choices[0].message.content.strip()
        # Handle cases where LLM might return "Score: 5"
        if "Score:" in score_text:
            score_text = score_text.split(":")[-1].strip()
        return int(score_text)
    except Exception as e:
        print(f"Error scoring answer: {e}")
        return 0

def run_evaluation():
    dataset_path = "evaluation_dataset.json"
    with open(dataset_path, "r") as f:
        dataset = json.load(f)

    kg_path = os.path.join("output", "aw-kg.ttl")
    graph = load_kg(kg_path)
    
    print("Building Indices...")
    standard_coll = build_standard_index(graph, db_path="./chroma_standard")
    kg_emb_coll = build_kg_embedding_index(graph, db_path="./chroma_kg_emb")

    results = []
    engine_totals = {
        "Standard RAG": {"total": 0, "n": 0, "wins": 0},
        "Graph RAG": {"total": 0, "n": 0, "wins": 0},
        "KG Embedding RAG": {"total": 0, "n": 0, "wins": 0}
    }

    for i, item in enumerate(dataset):
        q = item["question"]
        expected = item["answer"]
        print(f"\n[{i+1}/{len(dataset)}] Question: {q}")
        
        # Method A: Standard RAG
        std_ans, std_ctx = query_standard_rag(q, standard_coll)
        std_score = score_answer(q, std_ans, expected)
        
        # Method B: Graph RAG
        graph_ans, graph_ctx = query_graph_rag(q)
        graph_score = score_answer(q, graph_ans, expected)
        
        # Method C: KG Embedding RAG
        kg_ans, kg_ctx = query_kg_embedding_rag(q, kg_emb_coll)
        kg_score = score_answer(q, kg_ans, expected)
        
        # Update totals
        engine_totals["Standard RAG"]["total"] += std_score
        engine_totals["Standard RAG"]["n"] += 1
        engine_totals["Graph RAG"]["total"] += graph_score
        engine_totals["Graph RAG"]["n"] += 1
        engine_totals["KG Embedding RAG"]["total"] += kg_score
        engine_totals["KG Embedding RAG"]["n"] += 1
        
        # Track wins
        max_score = max(std_score, graph_score, kg_score)
        if std_score == max_score: engine_totals["Standard RAG"]["wins"] += 1
        if graph_score == max_score: engine_totals["Graph RAG"]["wins"] += 1
        if kg_score == max_score: engine_totals["KG Embedding RAG"]["wins"] += 1
        
        print(f"  Scores: Std={std_score}, Graph={graph_score}, KG_Emb={kg_score}")

        results.append({
            "question": q,
            "expected": expected,
            "standard_rag": {"answer": std_ans, "score": std_score, "context": std_ctx},
            "graph_rag": {"answer": graph_ans, "score": graph_score, "context": graph_ctx},
            "kg_embedding_rag": {"answer": kg_ans, "score": kg_score, "context": kg_ctx}
        })

    # Save to file
    output_path = "evaluation_results.json"
    with open(output_path, "w") as f:
        json.dump(results, f, indent=2)
    
    # ───────────────────────────────────────────────────────
    # Summary Dashboard
    # ───────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"{'RAG Engine':<25} {'Avg Score':>10} {'Winner Count':>15}")
    print("-" * 60)
    for name, stats in engine_totals.items():
        avg = round(stats['total'] / stats['n'], 1)
        wins = stats['wins']
        print(f"{name:<25} {avg:>10.1f} {wins:>15}")
    print(f"{'='*60}")
    print(f"\nFull results saved to {output_path}")

if __name__ == "__main__":
    run_evaluation()
