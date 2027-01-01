"""Evaluate reranker on seed questions Q1-Q10 (warm latency, CUDA device)."""
# ruff: noqa: T201
import asyncio
import logging
import sys
import time

from app.db.session import db
from app.services.real_embedder import RealEmbedder
from app.services.reranker import get_reranker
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
    results, applied = await hybrid_retrieve_with_rerank(
        conn, embedder, query, top_k=top_k, rerank=rerank
    )
    elapsed = time.perf_counter() - start
    return results, applied, elapsed


async def main():
    reranker = get_reranker()
    print(f"Reranker requested device: {reranker._device}")
    print(f"Reranker model: {reranker.model_name}")
    print("Warming up reranker (load once + dummy scoring pass)...")
    warmup_s = reranker.warmup()
    print(f"Reranker load_seconds: {reranker.load_seconds:.2f}")
    print(f"Reranker actual_device: {reranker.actual_device}")
    print(f"Reranker warmup_seconds: {warmup_s:.2f}")
    model = reranker.model_obj
    try:
        print(f"Reranker max_seq_length: {model.max_seq_length}")
    except Exception:
        print("Reranker max_seq_length: unknown")
    if reranker._device == "cuda":
        assert reranker.actual_device and reranker.actual_device.startswith("cuda"), (
            f"expected cuda runtime device, got {reranker.actual_device}"
        )

    await db.connect()
    embedder = RealEmbedder()

    # Warm the embedder too (first call loads/compiles).
    embedder.embed("warmup query")

    # Measure rerank scoring time in isolation (20 candidates, warm model).
    print("\n=== SCORING PROFILE (warm, 20 candidates) ===")
    async with db.connection() as conn:
        results, _ = await hybrid_retrieve_with_rerank(
            conn, embedder, QUESTIONS[0], top_k=20, rerank=False
        )
    texts = [r.parent_content for r in results]
    print(f"candidate_count: {len(texts)}")
    chars_min = min(len(t) for t in texts)
    chars_max = max(len(t) for t in texts)
    print(f"candidate_chars_min_max: {chars_min}-{chars_max}")
    try:
        tokenizer = model.tokenizer
        token_lens = [len(tokenizer.encode(QUESTIONS[0] + t)) for t in texts]
        print(f"candidate_tokens_min_max: {min(token_lens)}-{max(token_lens)}")
    except Exception:
        print("candidate_tokens_min_max: unknown")
    scoring_times = []
    for _ in range(3):
        t0 = time.perf_counter()
        reranker.score_pairs(QUESTIONS[0], texts)
        scoring_times.append(time.perf_counter() - t0)
        print(
            f"score_pairs batch_size={reranker.batch_size}: "
            f"{scoring_times[-1] * 1000:.1f}ms"
        )
    print(f"scoring_min_ms: {min(scoring_times) * 1000:.1f}")

    print("\n=== WARM LATENCY PER SEED QUERY (rerank=True, top_k=3) ===")
    print("Q# | Top-3 chunk ids | Warm latency (ms)")
    print("---|-----------------|-------------------")
    latencies = []
    for i, q in enumerate(QUESTIONS, 1):
        async with db.connection() as conn:
            results, applied, elapsed = await run_query(conn, embedder, q, 3, True)
        latencies.append(elapsed)
        ids = [r.chunk_id[:8] for r in results]
        print(f"Q{i} | {ids} | {elapsed * 1000:.1f} (rerank_applied={applied})")

    print("\n=== SUMMARY ===")
    print(f"load_seconds: {reranker.load_seconds:.2f}")
    print(f"actual_device: {reranker.actual_device}")
    print(
        "warm_latency_ms min/avg/max: "
        f"{min(latencies) * 1000:.1f} / "
        f"{sum(latencies) / len(latencies) * 1000:.1f} / "
        f"{max(latencies) * 1000:.1f}"
    )
    print(f"under_2s: {all(item < 2.0 for item in latencies)}")

    await db.disconnect()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    asyncio.run(main())
