"""Real embedder wired to config/models.yaml embedder role (Session 2B).

Loads the official Qwen3-Embedding-0.6B model from Hugging Face on CPU and
produces real embeddings. Resolves model name + dimensions from the active
profile's embedder role, so no model name is hardcoded in app code.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from sentence_transformers import SentenceTransformer

_MODELS_CONFIG = Path(settings.models_config_path)


@dataclass(frozen=True)
class RealEmbeddingResult:
    """A real embedding produced by the local model."""

    embedding: list[float]
    model: str
    dim: int


def load_embedder_role(config_path: Path = _MODELS_CONFIG) -> tuple[str, int, str]:
    """Return (model, dimensions, device) for the active profile's embedder role."""
    import yaml

    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    profile = data.get("active_profile", "local")
    embedder = data["profiles"][profile]["embedder"]
    return (
        embedder["model"],
        int(embedder["dimensions"]),
        str(embedder.get("device", "cpu")),
    )


class RealEmbedder:
    """Real local embedding provider resolved from config/models.yaml embedder role."""

    def __init__(
        self,
        model: str | None = None,
        dim: int | None = None,
        device: str = "cpu",
    ) -> None:
        if model is None or dim is None:
            cfg_model, cfg_dim, cfg_device = load_embedder_role()
            self.model = model or cfg_model
            self.dim = dim or cfg_dim
            device = cfg_device
        else:
            self.model = model
            self.dim = dim
        self._device = device
        self._model: SentenceTransformer | None = None

    @property
    def model_obj(self) -> SentenceTransformer:
        """Lazily load the SentenceTransformer model (downloads once on first use)."""
        if self._model is None:
            self._model = SentenceTransformer(self.model, device=self._device)
            reported = self._model.get_embedding_dimension()
            if reported != self.dim:
                raise ValueError(
                    f"model {self.model} reports {reported} dims, expected {self.dim} "
                    f"(schema VECTOR({self.dim}))"
                )
        return self._model

    def embed(self, text: str) -> RealEmbeddingResult:
        """Embed a single text with the real local model."""
        vector = self.model_obj.encode(text, convert_to_numpy=True)
        return RealEmbeddingResult(
            embedding=[float(v) for v in vector],
            model=self.model,
            dim=self.dim,
        )

    def embed_many(self, texts: list[str]) -> list[RealEmbeddingResult]:
        """Embed many texts with the real local model."""
        vectors = self.model_obj.encode(texts, convert_to_numpy=True)
        return [
            RealEmbeddingResult(
                embedding=[float(v) for v in vec],
                model=self.model,
                dim=self.dim,
            )
            for vec in vectors
        ]
