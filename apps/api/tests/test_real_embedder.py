"""Real embedder test (Session 2B). One real Qwen3-Embedding-0.6B embed."""
from app.services.real_embedder import RealEmbedder, load_embedder_role


def test_load_embedder_role_matches_schema():
    model, dim, device = load_embedder_role()
    assert model == "Qwen/Qwen3-Embedding-0.6B"
    assert dim == 1024  # must match chunks.embedding VECTOR(1024) in schema
    assert device == "cuda"


def test_real_embed_1024_dims():
    embedder = RealEmbedder()
    result = embedder.embed("the quick brown fox jumps over the lazy dog")
    assert result.model == "Qwen/Qwen3-Embedding-0.6B"
    assert result.dim == 1024
    assert len(result.embedding) == 1024
    # Non-degenerate vector
    assert any(v != 0.0 for v in result.embedding)
