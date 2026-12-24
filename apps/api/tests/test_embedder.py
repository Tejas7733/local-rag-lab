"""Tests for the fake deterministic embedder (Session 2B)."""
from app.services.embedder import EmbeddingResult, FakeEmbedder, load_embedder_role


def test_load_embedder_role_reads_config():
    model, dim = load_embedder_role()
    assert model == "Qwen/Qwen3-Embedding-0.6B"
    assert dim == 1024


def test_embedder_defaults_from_config():
    embedder = FakeEmbedder()
    assert embedder.model == "Qwen/Qwen3-Embedding-0.6B"
    assert embedder.dim == 1024


def test_embed_deterministic():
    embedder = FakeEmbedder(model="fake-model", dim=8)
    a = embedder.embed("hello world")
    b = embedder.embed("hello world")
    assert a == b


def test_embed_result_shape():
    embedder = FakeEmbedder(model="fake-model", dim=16)
    result = embedder.embed("some text")
    assert isinstance(result, EmbeddingResult)
    assert result.model == "fake-model"
    assert result.dim == 16
    assert len(result.embedding) == 16


def test_different_texts_different_vectors():
    embedder = FakeEmbedder(model="fake-model", dim=32)
    a = embedder.embed("alpha beta gamma")
    b = embedder.embed("delta epsilon zeta")
    assert a.embedding != b.embedding


def test_vector_unit_normalized():
    embedder = FakeEmbedder(model="fake-model", dim=64)
    result = embedder.embed("normalization check")
    norm = sum(v * v for v in result.embedding) ** 0.5
    assert abs(norm - 1.0) < 1e-6


def test_embed_many():
    embedder = FakeEmbedder(model="fake-model", dim=4)
    results = embedder.embed_many(["one", "two", "three"])
    assert len(results) == 3
    assert all(len(r.embedding) == 4 for r in results)
    assert results[0] == embedder.embed("one")
