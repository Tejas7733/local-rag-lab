"""Reranker service: cross-encoder re-scoring of retrieval candidates.

Loads bge-reranker-v2-m3 from config/models.yaml reranker role, CUDA device,
lazy load, batch scoring. Falls back gracefully if unavailable.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from app.core.config import settings

if TYPE_CHECKING:
    from app.services.retrieval import RetrievalResult
    from sentence_transformers import CrossEncoder

_MODELS_CONFIG = Path(settings.models_config_path)


@dataclass(frozen=True)
class RerankResult:
    """A reranked candidate with cross-encoder score."""

    chunk_id: str
    parent_id: str
    parent_content: str
    document_path: str
    dense_score: float | None
    fts_score: float | None
    rrf_score: float
    rerank_score: float


def load_reranker_role(config_path: Path = _MODELS_CONFIG) -> tuple[str, str, int, int]:
    """Return (model, device, batch_size, top_k) for the active profile's reranker role."""
    import yaml

    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    profile = data.get("active_profile", "local")
    reranker = data["profiles"][profile]["reranker"]
    return (
        reranker["model"],
        str(reranker.get("device", "cuda")),
        int(reranker.get("batch_size", 16)),
        int(reranker.get("top_k", 20)),
    )


class Reranker:
    """Cross-encoder reranker resolved from config/models.yaml reranker role."""

    def __init__(
        self,
        model: str | None = None,
        device: str = "cuda",
        batch_size: int = 16,
    ) -> None:
        if model is None:
            cfg_model, cfg_device, cfg_batch_size, _ = load_reranker_role()
            self.model_name = model or cfg_model
            device = cfg_device
            self.batch_size = batch_size
        else:
            self.model_name = model
            self.batch_size = batch_size
        self._device = device
        self._model: CrossEncoder | None = None
        self._available: bool | None = None

    @property
    def is_available(self) -> bool:
        """Check if reranker can be loaded (model exists, CUDA available, etc.)."""
        if self._available is not None:
            return self._available
        try:
            # Try to import and verify CUDA
            import torch

            if self._device == "cuda" and not torch.cuda.is_available():
                self._available = False
                return False
            self._available = True
        except Exception:
            self._available = False
        return self._available

    @property
    def model_obj(self) -> CrossEncoder:
        """Lazily load the CrossEncoder model."""
        if self._model is None:
            if not self.is_available:
                raise RuntimeError("Reranker not available")
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name, device=self._device)
        return self._model

    def score_pairs(self, query: str, texts: list[str]) -> list[float]:
        """Score (query, text) pairs in batches, return list of scores."""
        if not self.is_available:
            raise RuntimeError("Reranker not available")
        if not texts:
            return []
        model = self.model_obj
        pairs = [(query, text) for text in texts]
        scores = model.predict(pairs, batch_size=self.batch_size, convert_to_numpy=True)
        return [float(s) for s in scores]

    def rerank(
        self,
        query: str,
        results: list[RetrievalResult],
        top_k: int = 5,
    ) -> list[RerankResult]:
        """Rerank retrieval results with cross-encoder, return top-k with rerank_score."""
        if not self.is_available:
            raise RuntimeError("Reranker not available")

        if not results:
            return []

        # Take top candidates for reranking (config top_k or all if fewer)
        candidates = results[: min(len(results), self._get_rerank_top_k())]
        texts = [c.parent_content for c in candidates]

        scores = self.score_pairs(query, texts)

        reranked = [
            RerankResult(
                chunk_id=c.chunk_id,
                parent_id=c.parent_id,
                parent_content=c.parent_content,
                document_path=c.document_path,
                dense_score=c.dense_score,
                fts_score=c.fts_score,
                rrf_score=c.rrf_score,
                rerank_score=score,
            )
            for c, score in zip(candidates, scores, strict=False)
        ]

        # Sort by rerank_score descending
        reranked.sort(key=lambda x: x.rerank_score, reverse=True)

        return reranked[:top_k]

    def _get_rerank_top_k(self) -> int:
        """Get the reranker top_k from config."""
        _, _, _, top_k = load_reranker_role()
        return top_k


# Global singleton for lazy initialization
_reranker: Reranker | None = None


def get_reranker() -> Reranker:
    """Return a lazily created Reranker (device from config/models.yaml)."""
    global _reranker
    if _reranker is None:
        _reranker = Reranker()
    return _reranker
