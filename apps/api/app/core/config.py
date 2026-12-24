"""Application configuration using Pydantic Settings."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Anchor model config to repo root so tests pass regardless of CWD.
_REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Local RAG Lab API"
    app_version: str = "0.1.0"
    debug: bool = Field(default=False, description="Enable debug mode")
    host: str = Field(default="127.0.0.1", description="Host to bind")
    port: int = Field(default=8000, description="Port to bind")

    # Database
    database_url: str = Field(
        default="postgresql://postgres:postgres@127.0.0.1:5432/raglab",
        description="PostgreSQL connection URL with pgvector",
    )

    # Corpus path (outside repo, not committed)
    corpus_path: str = Field(
        default=r"C:\Users\Tejas\Documents\rag-corpus",
        description="Path to document corpus",
    )

    # Model configuration (roles resolved from config/models.yaml)
    models_config_path: str = Field(
        default=str(_REPO_ROOT / "config" / "models.yaml"),
        description="Path to model roles configuration",
    )


settings = Settings()
