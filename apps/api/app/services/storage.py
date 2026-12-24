"""Persistent storage for parent/child chunks with embeddings (Session 2B).

Inserts parent and chunk rows into `raglab_test`. Each chunk stores its
embedding vector, embedding model name, and embedding dimension. Full-text
search is maintained automatically by the GIN indexes on `to_tsvector(content)`.

Storing the same document twice does not duplicate parents/chunks:
`store_document` deletes existing parents (cascade removes chunks) for the
document and reinserts them, all within the caller's transaction.
"""
from app.db.models import DELETE_PARENTS_BY_DOCUMENT, INSERT_CHUNK, INSERT_PARENT
from app.services.chunker import ChunkConfig, chunk_document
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


async def store_document(
    conn,
    document_id,
    text: str,
    config: ChunkConfig,
    embedder=None,
    embeddings: dict[str, EmbeddingResult] | None = None,
) -> int:
    """Store parents + chunks for a document, delete-then-reinsert in one transaction.

    Embeddings must be pre-computed (via :meth:`EmbeddingResult.embed_many` off
    the event loop) and passed in ``embeddings``; no synchronous embedding happens
    inside the transaction. Returns the number of child chunks stored.
    Re-running for the same document_id does not duplicate rows.
    """
    await conn.execute(
        DELETE_PARENTS_BY_DOCUMENT, {"document_id": str(document_id)}
    )
    chunk_count = 0
    for parent in chunk_document(text, config):
        parent_id = await store_parent(
            conn,
            document_id,
            parent.content,
            parent.token_count,
            parent.char_start,
            parent.char_end,
        )
        for child in parent.children:
            if embeddings is not None:
                embedding = embeddings[child.content]
            else:
                embedding = embedder.embed(child.content)  # type: ignore[union-attr]
            await store_chunk(
                conn,
                parent_id,
                child.content,
                embedding,
                child.token_count,
                child.char_start,
                child.char_end,
            )
            chunk_count += 1
    return chunk_count
