"""Hybrid retrieval: dense + full-text arms merged with Reciprocal Rank Fusion.

Raw SQL only (pgvector cosine distance + PostgreSQL ts_rank). Winning child
chunks are mapped to their parent content, parents are deduped, and rank order
from RRF is preserved. No matches (or blank query) returns an empty list.

Reranking: cross-encoder re-scoring of top-20 candidates -> top-k with rerank_score.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass

from app.services.reranker import RerankResult

DENSE_SQL = """
    SELECT c.id::text AS chunk_id,
           1 - (c.embedding <=> %(vector)s::vector) AS score
    FROM chunks c
    WHERE c.embedding IS NOT NULL
    ORDER BY c.embedding <=> %(vector)s::vector, c.id
    LIMIT %(limit)s;
"""

# Natural-language questions rarely contain every term in one chunk, so build an
# OR tsquery over the stemmed/stopword-filtered lexemes ("a | b | c").
TSQUERY_SQL = """
    SELECT to_tsquery(
        'english',
        array_to_string(
            tsvector_to_array(to_tsvector('english', %(query)s)), ' | '
        )
    )::text;
"""

FTS_SQL = """
    SELECT c.id::text AS chunk_id,
           ts_rank(to_tsvector('english', c.content), %(tsquery)s::tsquery) AS score
    FROM chunks c
    WHERE to_tsvector('english', c.content) @@ %(tsquery)s::tsquery
    ORDER BY score DESC, c.id
    LIMIT %(limit)s;
"""

FETCH_PARENTS_SQL = """
    SELECT c.id::text AS chunk_id,
           c.parent_id::text AS parent_id,
           p.content AS parent_content,
           d.path AS document_path
    FROM chunks c
    JOIN parents p ON p.id = c.parent_id
    JOIN documents d ON d.id = p.document_id
    WHERE c.id = ANY(%(chunk_ids)s::uuid[]);
"""


@dataclass(frozen=True)
class RetrievalResult:
    """One ranked parent-level hit backed by its winning child chunk."""

    chunk_id: str
    parent_id: str
    parent_content: str
    document_path: str
    dense_score: float | None
    fts_score: float | None
    rrf_score: float


def rrf_merge(
    dense_ids: list[str],
    fts_ids: list[str],
    k: int = 60,
) -> list[tuple[str, float]]:
    """Fuse two ranked id lists with Reciprocal Rank Fusion, best rank first."""
    scores: dict[str, float] = {}
    for ids in (dense_ids, fts_ids):
        for rank, chunk_id in enumerate(ids, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def _vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in values) + "]"


async def hybrid_retrieve(
    conn,
    embedder,
    query: str,
    top_k: int = 5,
    *,
    candidate_k: int | None = None,
    rrf_k: int = 60,
) -> list[RetrievalResult]:
    """Run dense + FTS retrieval, fuse ranks with RRF, and map chunks to parents.

    Returns up to ``top_k`` unique-parent hits in fused rank order. Returns an
    empty list for a blank query, empty index, or no matches.
    """
    query = query.strip()
    if not query or top_k <= 0:
        return []
    limit = candidate_k if candidate_k is not None else max(top_k * 4, 20)

    embedding = await asyncio.to_thread(embedder.embed, query)
    dense_cursor = await conn.execute(
        DENSE_SQL, {"vector": _vector_literal(embedding.embedding), "limit": limit}
    )
    dense_rows = await dense_cursor.fetchall()

    tsquery_cursor = await conn.execute(TSQUERY_SQL, {"query": query})
    tsquery_row = await tsquery_cursor.fetchone()
    tsquery_text = tsquery_row[0] if tsquery_row else ""
    if tsquery_text:
        fts_cursor = await conn.execute(
            FTS_SQL, {"tsquery": tsquery_text, "limit": limit}
        )
        fts_rows = await fts_cursor.fetchall()
    else:
        fts_rows = []

    dense_ids = [row[0] for row in dense_rows]
    fts_ids = [row[0] for row in fts_rows]
    dense_scores = {row[0]: float(row[1]) for row in dense_rows}
    fts_scores = {row[0]: float(row[1]) for row in fts_rows}

    merged = rrf_merge(dense_ids, fts_ids, k=rrf_k)
    if not merged:
        return []

    parent_cursor = await conn.execute(
        FETCH_PARENTS_SQL, {"chunk_ids": [chunk_id for chunk_id, _ in merged]}
    )
    parent_rows = await parent_cursor.fetchall()
    parents = {row[0]: (row[1], row[2], row[3]) for row in parent_rows}

    results: list[RetrievalResult] = []
    seen_parents: set[str] = set()
    for chunk_id, rrf_score in merged:
        info = parents.get(chunk_id)
        if info is None:
            continue
        parent_id, parent_content, document_path = info
        if parent_id in seen_parents:
            continue
        seen_parents.add(parent_id)
        results.append(
            RetrievalResult(
                chunk_id=chunk_id,
                parent_id=parent_id,
                parent_content=parent_content,
                document_path=document_path,
                dense_score=dense_scores.get(chunk_id),
                fts_score=fts_scores.get(chunk_id),
                rrf_score=rrf_score,
            )
        )
        if len(results) >= top_k:
            break
    return results


async def hybrid_retrieve_with_rerank(
    conn,
    embedder,
    query: str,
    top_k: int = 5,
    *,
    candidate_k: int | None = None,
    rrf_k: int = 60,
    rerank: bool = True,
) -> tuple[list[RerankResult], bool]:
    """Run hybrid retrieval, optionally rerank top-20 candidates, return top-k.

    Returns (results, rerank_applied). If rerank=False or reranker unavailable,
    returns RRF-ordered results with rerank_score=None and rerank_applied=False.
    """
    from app.services.reranker import get_reranker

    # Get more candidates for reranking (default 20 from config)
    reranker = get_reranker()
    rerank_top_k = reranker._get_rerank_top_k() if reranker.is_available else 20
    candidate_limit = candidate_k if candidate_k is not None else max(rerank_top_k, top_k * 4, 20)

    # Run hybrid retrieval to get candidates
    results = await hybrid_retrieve(
        conn,
        embedder,
        query,
        top_k=rerank_top_k,
        candidate_k=candidate_limit,
        rrf_k=rrf_k,
    )

    if not rerank or not results:
        # Return RRF order with rerank_score=None
        rerank_results = [
            RerankResult(
                chunk_id=r.chunk_id,
                parent_id=r.parent_id,
                parent_content=r.parent_content,
                document_path=r.document_path,
                dense_score=r.dense_score,
                fts_score=r.fts_score,
                rrf_score=r.rrf_score,
                rerank_score=None,
            )
            for r in results[:top_k]
        ]
        return rerank_results, False

    # Try to rerank
    if not reranker.is_available:
        rerank_results = [
            RerankResult(
                chunk_id=r.chunk_id,
                parent_id=r.parent_id,
                parent_content=r.parent_content,
                document_path=r.document_path,
                dense_score=r.dense_score,
                fts_score=r.fts_score,
                rrf_score=r.rrf_score,
                rerank_score=None,
            )
            for r in results[:top_k]
        ]
        return rerank_results, False

    try:
        reranked = reranker.rerank(query, results, top_k=top_k)
        return reranked, True
    except Exception:
        # Fallback to RRF order on any reranker error
        rerank_results = [
            RerankResult(
                chunk_id=r.chunk_id,
                parent_id=r.parent_id,
                parent_content=r.parent_content,
                document_path=r.document_path,
                dense_score=r.dense_score,
                fts_score=r.fts_score,
                rrf_score=r.rrf_score,
                rerank_score=None,
            )
            for r in results[:top_k]
        ]
        return rerank_results, False
