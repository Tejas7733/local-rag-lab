"""Tests for hybrid retrieval: RRF merge, dense+FTS service, /retrieve endpoint, reranker."""
import pytest
from app.api.retrieve import get_embedder
from app.db.models import INSERT_DOCUMENT
from app.db.session import db
from app.main import app
from app.services.embedder import EmbeddingResult
from app.services.retrieval import (
    RetrievalResult,
    hybrid_retrieve,
    hybrid_retrieve_with_rerank,
    rrf_merge,
)
from app.services.storage import store_chunk, store_parent
from httpx import ASGITransport, AsyncClient

DIM = 1024


class FixedReranker:
    """Test reranker returning fixed scores for deterministic ordering."""

    def __init__(
        self,
        scores: list[float] | None = None,
        content_scores: dict[str, float] | None = None,
    ) -> None:
        self.scores = scores
        self.content_scores = content_scores
        self.calls = 0

    @property
    def is_available(self) -> bool:
        return True

    def _get_rerank_top_k(self) -> int:
        return 20

    def rerank(self, query: str, results: list[RetrievalResult], top_k: int = 5):
        from app.services.reranker import RerankResult

        self.calls += 1
        scores = self.scores or []
        reranked = []
        for i, r in enumerate(results):
            if self.content_scores is not None:
                score = self.content_scores.get(r.parent_content, 0.0)
            else:
                score = scores[i] if i < len(scores) else 0.0
            reranked.append(
                RerankResult(
                    chunk_id=r.chunk_id,
                    parent_id=r.parent_id,
                    parent_content=r.parent_content,
                    document_path=r.document_path,
                    dense_score=r.dense_score,
                    fts_score=r.fts_score,
                    rrf_score=r.rrf_score,
                    rerank_score=score,
                )
            )
        reranked.sort(key=lambda x: x.rerank_score, reverse=True)
        return reranked[:top_k]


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

    import app.services.reranker as reranker_module

    class UnavailableReranker:
        @property
        def is_available(self) -> bool:
            return False

        def _get_rerank_top_k(self) -> int:
            return 20

    original_get_reranker = reranker_module.get_reranker
    reranker_module.get_reranker = lambda: UnavailableReranker()
    try:
        app.dependency_overrides[get_embedder] = lambda: FixedEmbedder(0)
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/retrieve", json={"query": "needle", "top_k": 5}
                )
        finally:
            app.dependency_overrides.clear()
    finally:
        reranker_module.get_reranker = original_get_reranker

    assert response.status_code == 200
    data = response.json()
    assert data["rerank_applied"] is False
    results = data["results"]
    assert [r["chunk_id"] for r in results] == [fts_id, dense_id]
    assert set(results[0]) == {
        "chunk_id",
        "parent_content",
        "document_path",
        "dense_score",
        "fts_score",
        "rrf_score",
        "rerank_score",
    }
    assert results[0]["parent_content"] == "FTS parent content"
    assert results[0]["document_path"] == "fts.md"
    assert results[1]["fts_score"] is None
    assert all(r["rerank_score"] is None for r in results)


@pytest.mark.asyncio
async def test_retrieve_endpoint_empty_db_returns_empty_results():
    import app.services.reranker as reranker_module

    class UnavailableReranker:
        @property
        def is_available(self) -> bool:
            return False

        def _get_rerank_top_k(self) -> int:
            return 20

    original_get_reranker = reranker_module.get_reranker
    reranker_module.get_reranker = lambda: UnavailableReranker()
    try:
        app.dependency_overrides[get_embedder] = lambda: FixedEmbedder(0)
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/retrieve", json={"query": "needle", "top_k": 5}
                )
        finally:
            app.dependency_overrides.clear()
    finally:
        reranker_module.get_reranker = original_get_reranker

    assert response.status_code == 200
    data = response.json()
    assert data == {"results": [], "rerank_applied": False}


@pytest.mark.asyncio
async def test_retrieve_endpoint_rejects_blank_query_and_bad_top_k():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        blank = await client.post("/api/v1/retrieve", json={"query": "   ", "top_k": 5})
        bad_k = await client.post("/api/v1/retrieve", json={"query": "needle", "top_k": 0})
    assert blank.status_code == 422
    assert bad_k.status_code == 422


# --- Reranker tests (Issue #19) ---


def test_reranker_reorders_by_score():
    """FixedReranker reorders candidates by provided scores."""
    reranker = FixedReranker(scores=[0.1, 0.9, 0.5])
    from app.services.retrieval import RetrievalResult

    candidates = [
        RetrievalResult("c1", "p1", "content 1", "doc1.md", 0.8, 0.1, 0.5),
        RetrievalResult("c2", "p2", "content 2", "doc2.md", 0.7, 0.2, 0.4),
        RetrievalResult("c3", "p3", "content 3", "doc3.md", 0.6, 0.3, 0.3),
    ]
    reranked = reranker.rerank("query", candidates, top_k=3)
    assert [r.chunk_id for r in reranked] == ["c2", "c3", "c1"]
    assert reranked[0].rerank_score == 0.9
    assert reranked[1].rerank_score == 0.5
    assert reranked[2].rerank_score == 0.1


@pytest.mark.asyncio
async def test_hybrid_retrieve_with_rerank_applies_fake_reranker():
    """hybrid_retrieve_with_rerank uses fake reranker and returns rerank_score."""
    async with db.transaction() as conn:
        _, [id1] = await _seed_doc(
            conn, "doc1.md", "11" * 32, "Parent A", [("chunk A", _vec(0))]
        )
        _, [id2] = await _seed_doc(
            conn, "doc2.md", "22" * 32, "Parent B", [("chunk B", _vec(1))]
        )
        _, [id3] = await _seed_doc(
            conn, "doc3.md", "33" * 32, "Parent C", [("chunk C", _vec(2))]
        )

    # Patch get_reranker to return our fixed reranker
    import app.services.reranker as reranker_module

    fixed_reranker = FixedReranker(
        content_scores={"Parent A": 0.1, "Parent B": 0.9, "Parent C": 0.5}
    )  # Reorders: B, C, A regardless of input order
    original_get_reranker = reranker_module.get_reranker
    reranker_module.get_reranker = lambda: fixed_reranker
    try:
        async with db.connection() as conn:
            results, applied = await hybrid_retrieve_with_rerank(
                conn, FixedEmbedder(0), "needle", top_k=3, rerank=True
            )
    finally:
        reranker_module.get_reranker = original_get_reranker

    assert applied is True
    assert len(results) == 3
    assert [r.chunk_id for r in results] == [id2, id3, id1]
    assert results[0].rerank_score == 0.9
    assert results[1].rerank_score == 0.5
    assert results[2].rerank_score == 0.1
    assert all(r.rerank_score is not None for r in results)


@pytest.mark.asyncio
async def test_hybrid_retrieve_with_rerank_false_returns_rrf_order():
    """rerank=False returns RRF order with rerank_score=None."""
    async with db.transaction() as conn:
        _, [id1] = await _seed_doc(
            conn, "doc1.md", "11" * 32, "Parent A", [("chunk A", _vec(0))]
        )
        _, [id2] = await _seed_doc(
            conn, "doc2.md", "22" * 32, "Parent B", [("chunk B", _vec(1))]
        )

    async with db.connection() as conn:
        results, applied = await hybrid_retrieve_with_rerank(
            conn, FixedEmbedder(0), "needle", top_k=2, rerank=False
        )

    assert applied is False
    assert len(results) == 2
    assert all(r.rerank_score is None for r in results)


@pytest.mark.asyncio
async def test_hybrid_retrieve_with_rerank_unavailable_falls_back():
    """Unavailable reranker falls back to RRF order with rerank_score=None."""
    import app.services.reranker as reranker_module

    class UnavailableReranker:
        @property
        def is_available(self) -> bool:
            return False

        def _get_rerank_top_k(self) -> int:
            return 20

    original_get_reranker = reranker_module.get_reranker
    reranker_module.get_reranker = lambda: UnavailableReranker()
    try:
        async with db.transaction() as conn:
            _, [id1] = await _seed_doc(
                conn, "doc1.md", "11" * 32, "Parent A", [("chunk A", _vec(0))]
            )
            _, [id2] = await _seed_doc(
                conn, "doc2.md", "22" * 32, "Parent B", [("chunk B", _vec(1))]
            )

        async with db.connection() as conn:
            results, applied = await hybrid_retrieve_with_rerank(
                conn, FixedEmbedder(0), "needle", top_k=2, rerank=True
            )
    finally:
        reranker_module.get_reranker = original_get_reranker

    assert applied is False
    assert len(results) == 2
    assert all(r.rerank_score is None for r in results)


@pytest.mark.asyncio
async def test_retrieve_endpoint_rerank_flag_default_true():
    """Endpoint defaults rerank=true and includes rerank_score and rerank_applied."""
    async with db.transaction() as conn:
        _, [id1] = await _seed_doc(
            conn, "doc1.md", "11" * 32, "Parent A", [("chunk A", _vec(0))]
        )

    import app.services.reranker as reranker_module

    fixed_reranker = FixedReranker(scores=[0.9])
    original_get_reranker = reranker_module.get_reranker
    reranker_module.get_reranker = lambda: fixed_reranker
    try:
        app.dependency_overrides[get_embedder] = lambda: FixedEmbedder(0)
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/retrieve", json={"query": "needle", "top_k": 5}
                )
        finally:
            app.dependency_overrides.clear()
    finally:
        reranker_module.get_reranker = original_get_reranker

    assert response.status_code == 200
    data = response.json()
    assert data["rerank_applied"] is True
    assert len(data["results"]) == 1
    assert "rerank_score" in data["results"][0]
    assert data["results"][0]["rerank_score"] == 0.9


@pytest.mark.asyncio
async def test_retrieve_endpoint_rerank_false_returns_rrf_order():
    """Endpoint with rerank=false returns RRF order, rerank_applied=false, rerank_score=null."""
    async with db.transaction() as conn:
        _, [id1] = await _seed_doc(
            conn, "doc1.md", "11" * 32, "Parent A", [("chunk A", _vec(0))]
        )
        _, [id2] = await _seed_doc(
            conn, "doc2.md", "22" * 32, "Parent B", [("chunk B", _vec(1))]
        )

    app.dependency_overrides[get_embedder] = lambda: FixedEmbedder(0)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/v1/retrieve", json={"query": "needle", "top_k": 5, "rerank": False}
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert data["rerank_applied"] is False
    assert len(data["results"]) == 2
    assert all(r["rerank_score"] is None for r in data["results"])


@pytest.mark.asyncio
async def test_retrieve_endpoint_rerank_unavailable_fallback():
    """Endpoint falls back to RRF when reranker unavailable, rerank_applied=false."""
    import app.services.reranker as reranker_module

    class UnavailableReranker:
        @property
        def is_available(self) -> bool:
            return False

        def _get_rerank_top_k(self) -> int:
            return 20

    original_get_reranker = reranker_module.get_reranker
    reranker_module.get_reranker = lambda: UnavailableReranker()
    try:
        async with db.transaction() as conn:
            _, [id1] = await _seed_doc(
                conn, "doc1.md", "11" * 32, "Parent A", [("chunk A", _vec(0))]
            )
            _, [id2] = await _seed_doc(
                conn, "doc2.md", "22" * 32, "Parent B", [("chunk B", _vec(1))]
            )

        app.dependency_overrides[get_embedder] = lambda: FixedEmbedder(0)
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/v1/retrieve", json={"query": "needle", "top_k": 5}
                )
        finally:
            app.dependency_overrides.clear()
    finally:
        reranker_module.get_reranker = original_get_reranker

    assert response.status_code == 200
    data = response.json()
    assert data["rerank_applied"] is False
    assert len(data["results"]) == 2
    assert all(r["rerank_score"] is None for r in data["results"])


def test_get_reranker_returns_singleton():
    """get_reranker returns the same process-wide instance (loads once)."""
    import app.services.reranker as reranker_module

    original = reranker_module._reranker
    reranker_module._reranker = None
    try:
        first = reranker_module.get_reranker()
        second = reranker_module.get_reranker()
        assert first is second
    finally:
        reranker_module._reranker = original


def test_reranker_resolves_device_from_config():
    """Reranker uses model/device/batch_size from config/models.yaml reranker role."""
    from app.services.reranker import Reranker, load_reranker_role

    model, device, batch_size, _ = load_reranker_role()
    reranker = Reranker()
    assert reranker.model_name == model
    assert reranker._device == device
    assert reranker.batch_size == batch_size
