"""Tests for parent/chunk storage with embeddings + FTS (Session 2B)."""
import uuid

import pytest
from app.db.models import INSERT_DOCUMENT
from app.db.session import db
from app.services.chunker import ChunkConfig
from app.services.embedder import FakeEmbedder
from app.services.storage import store_chunk, store_document, store_parent


@pytest.mark.asyncio
async def test_store_parent_and_chunk_with_embedding():
    embedder = FakeEmbedder(model="fake-model", dim=1024)
    async with db.transaction() as conn:
        doc = await conn.execute(
            INSERT_DOCUMENT,
            {
                "path": "doc1.txt",
                "sha256": "ab" * 32,
                "size_bytes": 10,
                "modified_at": "2026-01-01T00:00:00+00:00",
            },
        )
        doc_id = (await doc.fetchone())[0]

        parent_id = await store_parent(
            conn,
            doc_id,
            "the quick brown fox jumps over the lazy dog",
            token_count=9,
            char_start=0,
            char_end=43,
        )

        result = embedder.embed("the quick brown fox")
        chunk_id = await store_chunk(
            conn,
            parent_id,
            "the quick brown fox",
            result,
            token_count=4,
            char_start=0,
            char_end=16,
        )

    assert isinstance(uuid.UUID(str(parent_id)), uuid.UUID)
    assert isinstance(uuid.UUID(str(chunk_id)), uuid.UUID)

    async with db.connection() as conn:
        row = await conn.execute(
            "SELECT content, embedding, embedding_model, embedding_dim FROM chunks WHERE id = %s",
            (str(chunk_id),),
        )
        stored = await row.fetchone()
    assert stored is not None
    assert stored[0] == "the quick brown fox"
    assert stored[2] == "fake-model"
    assert stored[3] == 1024
    assert len(stored[1].strip("[]").split(",")) == 1024


@pytest.mark.asyncio
async def test_chunk_fts_searchable():
    embedder = FakeEmbedder(model="fake-model", dim=1024)
    async with db.transaction() as conn:
        doc = await conn.execute(
            INSERT_DOCUMENT,
            {
                "path": "doc2.txt",
                "sha256": "cd" * 32,
                "size_bytes": 10,
                "modified_at": "2026-01-01T00:00:00+00:00",
            },
        )
        doc_id = (await doc.fetchone())[0]
        parent_id = await store_parent(
            conn,
            doc_id,
            "unique fts needle in haystack",
            token_count=5,
            char_start=0,
            char_end=27,
        )
        result = embedder.embed("unique fts needle")
        await store_chunk(
            conn,
            parent_id,
            "unique fts needle",
            result,
            token_count=3,
            char_start=0,
            char_end=16,
        )

    async with db.connection() as conn:
        fts_sql = (
            "SELECT id FROM chunks "
            "WHERE to_tsvector('english', content) @@ plainto_tsquery('english', 'needle')"
        )
        row = await conn.execute(fts_sql)
        found = await row.fetchone()
    assert found is not None


@pytest.mark.asyncio
async def test_store_twice_no_duplication():
    """Storing the same document twice must not duplicate parents/chunks."""
    embedder = FakeEmbedder(model="fake-model", dim=1024)
    config = ChunkConfig(parent_size=1000, parent_overlap=200, child_size=200, child_overlap=40)
    text = "the quick brown fox jumps over the lazy dog. " * 20

    async def counts(conn):
        p = await conn.execute("SELECT count(*) FROM parents")
        parent_count = (await p.fetchone())[0]
        c = await conn.execute("SELECT count(*) FROM chunks")
        chunk_count = (await c.fetchone())[0]
        return parent_count, chunk_count

    async with db.transaction() as conn:
        doc = await conn.execute(
            INSERT_DOCUMENT,
            {
                "path": "doc3.txt",
                "sha256": "ef" * 32,
                "size_bytes": 10,
                "modified_at": "2026-01-01T00:00:00+00:00",
            },
        )
        doc_id = (await doc.fetchone())[0]

        # First store
        n1 = await store_document(conn, doc_id, text, config, embedder)
        p1, c1 = await counts(conn)
        assert n1 == c1  # store_document returns chunk count

        # Second store — counts must be unchanged
        n2 = await store_document(conn, doc_id, text, config, embedder)
        p2, c2 = await counts(conn)
        assert n2 == n1
        assert p2 == p1
        assert c2 == c1
