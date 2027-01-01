"""Hybrid retrieval endpoint (Issue #17, #19)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator

from app.db.session import db
from app.services.real_embedder import RealEmbedder
from app.services.retrieval import hybrid_retrieve_with_rerank

router = APIRouter(tags=["retrieval"])

_embedder: RealEmbedder | None = None


def get_embedder() -> RealEmbedder:
    """Return a lazily created RealEmbedder (device from config/models.yaml)."""
    global _embedder
    if _embedder is None:
        _embedder = RealEmbedder()
    return _embedder


class RetrieveRequest(BaseModel):
    """Query and result count for hybrid retrieval with optional reranking."""

    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)
    rerank: bool = Field(default=True, description="Enable cross-encoder reranking")

    @field_validator("query")
    @classmethod
    def query_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("query must not be blank")
        return value


class RetrieveHit(BaseModel):
    """One parent-level retrieval hit with per-arm, fused, and rerank scores."""

    chunk_id: str
    parent_content: str
    document_path: str
    dense_score: float | None = None
    fts_score: float | None = None
    rrf_score: float
    rerank_score: float | None = None


class RetrieveResponse(BaseModel):
    """Response for POST /retrieve."""

    results: list[RetrieveHit]
    rerank_applied: bool


@router.post("/retrieve", response_model=RetrieveResponse)
async def retrieve(
    request: RetrieveRequest,
    embedder: RealEmbedder = Depends(get_embedder),  # noqa: B008
) -> RetrieveResponse:
    """Hybrid dense + full-text retrieval with RRF fusion, optional reranking, and parent fetch."""
    async with db.connection() as conn:
        results, rerank_applied = await hybrid_retrieve_with_rerank(
            conn, embedder, request.query, request.top_k, rerank=request.rerank
        )
    return RetrieveResponse(
        rerank_applied=rerank_applied,
        results=[
            RetrieveHit(
                chunk_id=result.chunk_id,
                parent_content=result.parent_content,
                document_path=result.document_path,
                dense_score=result.dense_score,
                fts_score=result.fts_score,
                rrf_score=result.rrf_score,
                rerank_score=result.rerank_score,
            )
            for result in results
        ]
    )
