"""Fake deterministic embedder (Session 2B).

Resolves the embedder role (model name + dimensions) from config/models.yaml and
produces deterministic, unit-normalized vectors from a text hash. No model weights
are downloaded. Same text + config always yields the same vector.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from math import sqrt
from pathlib import Path

import yaml
from app.core.config import settings

_MODELS_CONFIG = Path(settings.models_config_path)


@dataclass(frozen=True)
class EmbeddingResult:
    """A single deterministic embedding."""

    embedding: list[float]
    model: str
    dim: int


def load_embedder_role(config_path: Path = _MODELS_CONFIG) -> tuple[str, int]:
    """Return (model, dimensions) for the active profile's embedder role."""
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    profile = data.get("active_profile", "local")
    embedder = data["profiles"][profile]["embedder"]
    return embedder["model"], int(embedder["dimensions"])


def _stable_vector(text: str, dim: int) -> list[float]:
    """Deterministic unit-normalized vector derived from a text hash."""
    digest = sha256(text.encode("utf-8")).digest()
    values = [(digest[i % len(digest)] / 255.0) * 2.0 - 1.0 for i in range(dim)]
    norm = sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]


class FakeEmbedder:
    """Deterministic embedding provider resolved from config/models.yaml embedder role."""

    def __init__(self, model: str | None = None, dim: int | None = None) -> None:
        if model is None or dim is None:
            cfg_model, cfg_dim = load_embedder_role()
            self.model = model or cfg_model
            self.dim = dim or cfg_dim
        else:
            self.model = model
            self.dim = dim

    def embed(self, text: str) -> EmbeddingResult:
        """Embed a single text deterministically."""
        return EmbeddingResult(
            embedding=_stable_vector(text, self.dim),
            model=self.model,
            dim=self.dim,
        )

    def embed_many(self, texts: list[str]) -> list[EmbeddingResult]:
        """Embed many texts deterministically."""
        return [self.embed(text) for text in texts]
