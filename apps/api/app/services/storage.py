"""Persistent storage for parent/child chunks with embeddings (Session 2B).

Inserts parent and chunk rows into `raglab_test`. Each chunk stores its
embedding vector, embedding model name, and embedding dimension. Full-text
search is maintained automatically by the GIN indexes on `to_tsvector(content)`.
"""
from app.db.models import INSERT_CHUNK, INSERT_PARENT
from app.services.embedder import EmbeddingResult


async def store_parent(
    conn,
    document_id,
    content: str,
    token_count: int,
    char_start: int,
    char_end: int,
):
    """Insert a parent row and return its id."""
    result = await conn.execute(
        INSERT_PARENT,
        {
            "document_id": str(document_id),
            "content": content,
            "token_count": token_count,
            "char_start": char_start,
            "char_end": char_end,
        },
    )
    row = await result.fetchone()
    return row[0]


async def store_chunk(
    conn,
    parent_id,
    content: str,
    embedding: EmbeddingResult,
    token_count: int,
    char_start: int,
    char_end: int,
):
    """Insert a child chunk row with embedding/model/dims and return its id."""
    vector_literal = "[" + ",".join(f"{v:.6f}" for v in embedding.embedding) + "]"
    result = await conn.execute(
        INSERT_CHUNK,
        {
            "parent_id": str(parent_id),
            "content": content,
            "embedding": vector_literal,
            "token_count": token_count,
            "char_start": char_start,
            "char_end": char_end,
            "embedding_model": embedding.model,
            "embedding_dim": embedding.dim,
        },
    )
    row = await result.fetchone()
    return row[0]
