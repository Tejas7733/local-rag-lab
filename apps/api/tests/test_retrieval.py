"""Tests for hybrid retrieval: RRF merge, dense+FTS service, /retrieve endpoint."""
import pytest
from app.api.retrieve import get_embedder
from app.db.models import INSERT_DOCUMENT
from app.db.session import db
from app.main import app
from app.services.embedder import EmbeddingResult
from app.services.retrieval import hybrid_retrieve, rrf_merge
from app.services.storage import store_chunk, store_parent
from httpx import ASGITransport, AsyncClient

DIM = 1024


def _vec(axis: int = 0) -> list[float]:
    vector = [0.0] * DIM
    vector[axis] = 1.0
    return vector


class FixedEmbedder:
    """Test embedder returning a fixed one-hot query vector."""

    def __init__(self, axis: int = 0) -> None:
        self.axis = axis
        self.calls = 0

    def embed(self, text: str) -> EmbeddingResult:
        self.calls += 1
        return EmbeddingResult(embedding=_vec(self.axis), model="fixed", dim=DIM)


async def _seed_doc(conn, path: str, sha: str, parent_content: str, chunks):
    """Insert document + parent + child chunks; chunks = [(text, vector), ...]."""
    doc = await conn.execute(
        INSERT_DOCUMENT,
        {
            "path": path,
            "sha256": sha,
            "size_bytes": 10,
            "modified_at": "2026-01-01T00:00:00+00:00",
        },
    )
    doc_id = (await doc.fetchone())[0]
    parent_id = await store_parent(
        conn, doc_id, parent_content, len(parent_content.split()), 0, len(parent_content)
    )
    chunk_ids = []
    for content, vector in chunks:
        chunk_id = await store_chunk(
            conn,
            parent_id,
            content,
            EmbeddingResult(embedding=vector, model="fixed", dim=DIM),
            len(content.split()),
            0,
            len(content),
        )
        chunk_ids.append(str(chunk_id))
    return str(parent_id), chunk_ids


def test_rrf_merge_scores_and_order():
    merged = rrf_merge(["a", "b"], ["b", "c"], k=60)
    scores = dict(merged)
    assert [chunk_id for chunk_id, _ in merged] == ["b", "a", "c"]
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["c"] == pytest.approx(1 / 62)


def test_rrf_merge_tie_break_deterministic():
    first = rrf_merge(["z"], ["a"], k=60)
    second = rrf_merge(["z"], ["a"], k=60)
    assert first == second
    assert [chunk_id for chunk_id, _ in first] == ["a", "z"]


@pytest.mark.asyncio
async def test_hybrid_retrieve_empty_query_skips_embedding():
    embedder = FixedEmbedder()
    assert await hybrid_retrieve(None, embedder, "   ", 5) == []
    assert embedder.calls == 0


@pytest.mark.asyncio
async def test_hybrid_retrieve_empty_db_returns_empty():
    async with db.connection() as conn:
        results = await hybrid_retrieve(conn, FixedEmbedder(), "needle", 5)
    assert results == []


@pytest.mark.asyncio
async def test_hybrid_retrieve_dense_fts_rrf_and_scores():
    async with db.transaction() as conn:
        _, [dense_id] = await _seed_doc(
            conn, "dense.md", "11" * 32, "Dense parent content", [("dense only chunk", _vec(0))]
        )
        _, [fts_id] = await _seed_doc(
            conn, "fts.md", "22" * 32, "FTS parent content", [("needle exact term", _vec(1))]
        )

    async with db.connection() as conn:
        results = await hybrid_retrieve(conn, FixedEmbedder(0), "needle", 5)

    assert [r.chunk_id for r in results] == [fts_id, dense_id]
    fts_hit, dense_hit = results
    assert fts_hit.parent_content == "FTS parent content"
    assert fts_hit.document_path == "fts.md"
    assert fts_hit.dense_score == pytest.approx(0.0)
    assert fts_hit.fts_score is not None and fts_hit.fts_score > 0
    assert fts_hit.rrf_score == pytest.approx(1 / 62 + 1 / 61)

    assert dense_hit.parent_content == "Dense parent content"
    assert dense_hit.document_path == "dense.md"
    assert dense_hit.dense_score == pytest.approx(1.0)
    assert dense_hit.fts_score is None
    assert dense_hit.rrf_score == pytest.approx(1 / 61)


@pytest.mark.asyncio
async def test_hybrid_retrieve_dedupes_parents_keeps_rank_order():
    async with db.transaction() as conn:
        _, [chunk_a, chunk_b] = await _seed_doc(
            conn,
            "dup.md",
            "33" * 32,
            "Single parent content",
            [("needle first", _vec(0)), ("needle second", _vec(0))],
        )

    async with db.connection() as conn:
        results = await hybrid_retrieve(conn, FixedEmbedder(0), "needle", 5)

    assert len(results) == 1
    assert results[0].parent_content == "Single parent content"
    assert results[0].chunk_id in {chunk_a, chunk_b}


@pytest.mark.asyncio
async def test_hybrid_retrieve_fts_matches_partial_terms_for_questions():
    async with db.transaction() as conn:
        _, [chunk_id] = await _seed_doc(
            conn, "fts.md", "44" * 32, "FTS parent content", [("needle exact term", _vec(1))]
        )

    async with db.connection() as conn:
        results = await hybrid_retrieve(
            conn, FixedEmbedder(0), "completely unrelated needle phrasing", 5
        )
    hit = next(r for r in results if r.chunk_id == chunk_id)
    assert hit.fts_score is not None and hit.fts_score > 0


@pytest.mark.asyncio
async def test_hybrid_retrieve_respects_top_k():
    async with db.transaction() as conn:
        for i in range(3):
            await _seed_doc(
                conn,
                f"doc{i}.md",
                f"{i + 4}" * 32,
                f"Parent {i}",
                [(f"needle doc{i}", _vec(i % 2))],
            )

    async with db.connection() as conn:
        results = await hybrid_retrieve(conn, FixedEmbedder(0), "needle", 2)
    assert len(results) == 2


@pytest.mark.asyncio
async def test_retrieve_endpoint_returns_fused_results():
    async with db.transaction() as conn:
        _, [dense_id] = await _seed_doc(
            conn, "dense.md", "aa" * 32, "Dense parent content", [("dense only chunk", _vec(0))]
        )
        _, [fts_id] = await _seed_doc(
            conn, "fts.md", "bb" * 32, "FTS parent content", [("needle exact term", _vec(1))]
        )

    app.dependency_overrides[get_embedder] = lambda: FixedEmbedder(0)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/v1/retrieve", json={"query": "needle", "top_k": 5})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    results = response.json()["results"]
    assert [r["chunk_id"] for r in results] == [fts_id, dense_id]
    assert set(results[0]) == {
        "chunk_id",
        "parent_content",
        "document_path",
        "dense_score",
        "fts_score",
        "rrf_score",
    }
    assert results[0]["parent_content"] == "FTS parent content"
    assert results[0]["document_path"] == "fts.md"
    assert results[1]["fts_score"] is None


@pytest.mark.asyncio
async def test_retrieve_endpoint_empty_db_returns_empty_results():
    app.dependency_overrides[get_embedder] = lambda: FixedEmbedder(0)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/v1/retrieve", json={"query": "needle", "top_k": 5})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"results": []}


@pytest.mark.asyncio
async def test_retrieve_endpoint_rejects_blank_query_and_bad_top_k():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        blank = await client.post("/api/v1/retrieve", json={"query": "   ", "top_k": 5})
        bad_k = await client.post("/api/v1/retrieve", json={"query": "needle", "top_k": 0})
    assert blank.status_code == 422
    assert bad_k.status_code == 422
