"""Database models and queries for ingestion (Session 2A)."""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID


class IngestionStage(str, Enum):
    """Stages of the ingestion pipeline."""

    SCANNING = "scanning"
    HASHING = "hashing"
    PARSING = "parsing"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    COMPLETED = "completed"
    FAILED = "failed"


class IngestionStatus(str, Enum):
    """Status of an ingestion job."""

    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class Document:
    """Document metadata (deduplicated by SHA-256)."""

    id: UUID
    path: str
    sha256: str
    size_bytes: int
    modified_at: datetime
    created_at: datetime


@dataclass
class ParentChunk:
    """Parent chunk for parent-child retrieval."""

    id: UUID
    document_id: UUID
    content: str
    token_count: int
    char_start: int
    char_end: int
    created_at: datetime


@dataclass
class Chunk:
    """Child chunk with embedding and full-text search."""

    id: UUID
    parent_id: UUID
    content: str
    embedding: list[float] | None  # VECTOR(1024)
    token_count: int
    char_start: int
    char_end: int
    embedding_model: str | None
    embedding_dim: int | None
    created_at: datetime


@dataclass
class IngestionJob:
    """Ingestion job tracking."""

    id: UUID
    stage: IngestionStage
    status: IngestionStatus
    error_message: str | None
    files_total: int
    files_processed: int
    files_deduped: int
    chunks_created: int
    started_at: datetime
    completed_at: datetime | None


# ============================================================
# SQL Queries
# ============================================================

INSERT_DOCUMENT = """
    INSERT INTO documents (path, sha256, size_bytes, modified_at)
    VALUES (%(path)s, %(sha256)s, %(size_bytes)s, %(modified_at)s)
    ON CONFLICT (sha256) DO UPDATE SET
        path = EXCLUDED.path,
        size_bytes = EXCLUDED.size_bytes,
        modified_at = EXCLUDED.modified_at
    RETURNING id, (xmax = 0) AS is_new;
"""

GET_DOCUMENT_BY_SHA256 = """
    SELECT id, path, sha256, size_bytes, modified_at, created_at
    FROM documents
    WHERE sha256 = %s;
"""

INSERT_INGESTION_JOB = """
    INSERT INTO ingestion_jobs (stage, status, files_total)
    VALUES (%(stage)s, %(status)s, %(files_total)s)
    RETURNING id;
"""

UPDATE_INGESTION_JOB = """
    UPDATE ingestion_jobs
    SET stage = %(stage)s,
        status = %(status)s,
        error_message = %(error_message)s,
        files_processed = %(files_processed)s,
        files_deduped = %(files_deduped)s,
        chunks_created = %(chunks_created)s,
        completed_at = %(completed_at)s
    WHERE id = %(job_id)s;
"""

GET_INGESTION_JOB = """
    SELECT id, stage, status, error_message, files_total, files_processed,
           files_deduped, chunks_created, started_at, completed_at
    FROM ingestion_jobs
    WHERE id = %s;
"""

INSERT_PARENT = """
    INSERT INTO parents (document_id, content, token_count, char_start, char_end)
    VALUES (%(document_id)s, %(content)s, %(token_count)s, %(char_start)s, %(char_end)s)
    RETURNING id;
"""

INSERT_CHUNK = """
    INSERT INTO chunks (parent_id, content, embedding, token_count, char_start, char_end,
                        embedding_model, embedding_dim)
    VALUES (%(parent_id)s, %(content)s, %(embedding)s::vector, %(token_count)s,
            %(char_start)s, %(char_end)s, %(embedding_model)s, %(embedding_dim)s)
    RETURNING id;
"""

DELETE_PARENTS_BY_DOCUMENT = """
    DELETE FROM parents
    WHERE document_id = %(document_id)s;
"""

LIST_INGESTION_JOBS = """
    SELECT id, stage, status, error_message, files_total, files_processed,
           files_deduped, chunks_created, started_at, completed_at
    FROM ingestion_jobs
    ORDER BY started_at DESC
    LIMIT %s OFFSET %s;
"""
