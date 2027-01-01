"""Evaluate reranker on seed questions Q1-Q10."""
import asyncio
import sys
import time

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from app.db.session import db
from app.services.real_embedder import RealEmbedder
from app.services.retrieval import hybrid_retrieve_with_rerank


QUESTIONS = [
    "How do I create a FastAPI health endpoint and test it?",
    "How does pgvector store embeddings in PostgreSQL?",
    "What is the difference between exact search and HNSW index search in pgvector?",
    "How should chunk size and overlap affect retrieval quality?",
    "How does hybrid search combine dense vectors with full-text search?",
    "What does a reranker do after initial retrieval?",
    "How can Langfuse traces help evaluate a RAG pipeline?",
    "How would this local setup map to Cloud Run and Cloud SQL/AlloyDB on GCP?",
    "What is Tejas private salary?",
    "What did the corpus say about quantum gravity experiments?",
]


async def run_query(conn, embedder, query, top_k, rerank):
    start = time.perf_counter()
    results, applied = await hybrid_retrieve_with_rerank(conn, embedder, query, top_k=top_k, rerank=rerank)
    elapsed = time.perf_counter() - start
    return results, applied, elapsed


async def main():
    await db.connect()
    embedder = RealEmbedder()

    print("=== BEFORE RERANK (RRF only) ===")
    before_results = {}
    for i, q in enumerate(QUESTIONS, 1):
        async with db.connection() as conn:
            results, applied, elapsed = await run_query(conn, embedder, q, 3, False)
        before_results[i] = results
        print(f"Q{i}: {q[:60]}... ({elapsed*1000:.1f}ms)")
        for j, r in enumerate(results, 1):
            content = r.parent_content[:80].replace("\n", " ").replace("\U0001f680", "")
            print(f"  {j}. rrf={r.rrf_score:.4f} | {r.document_path} | {content}...")
        print()

    print("=== AFTER RERANK (with reranker) ===")
    after_results = {}
    for i, q in enumerate(QUESTIONS, 1):
        async with db.connection() as conn:
            results, applied, elapsed = await run_query(conn, embedder, q, 3, True)
        after_results[i] = results
        print(f"Q{i}: {q[:60]}... (rerank_applied={applied}) ({elapsed*1000:.1f}ms)")
        for j, r in enumerate(results, 1):
            content = r.parent_content[:80].replace("\n", " ").replace("\U0001f680", "")
            rr = f"{r.rerank_score:.4f}" if r.rerank_score is not None else "None"
            print(f"  {j}. rerank={rr} rrf={r.rrf_score:.4f} | {r.document_path} | {content}...")
        print()

    # Summary table
    print("=== SUMMARY TABLE ===")
    print("Q# | Before Top-3 (RRF) | After Top-3 (Rerank) | Latency Before | Latency After")
    print("---|------------------|----------------------|----------------|---------------")
    for i in range(1, 11):
        before = before_results.get(i, [])
        after = after_results.get(i, [])
        b_ids = [r.chunk_id[:8] for r in before]
        a_ids = [r.chunk_id[:8] for r in after]
        print(f"Q{i} | {b_ids} | {a_ids} | - | -")

    # Q5 movement analysis
    print("\n=== Q5 MOVEMENT ANALYSIS ===")
    b5 = before_results.get(5, [])
    a5 = after_results.get(5, [])
    print(f"Before (RRF): {[r.chunk_id[:8] for r in b5]}")
    print(f"After (rerank): {[r.chunk_id[:8] for r in a5]}")
    if b5 and a5:
        if b5[0].chunk_id != a5[0].chunk_id:
            print("Q5: Top result CHANGED after reranking")
        else:
            print("Q5: Top result SAME after reranking")

    await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())