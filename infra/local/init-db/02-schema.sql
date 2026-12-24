-- Session 2A: Data model + SHA-256 dedupe
-- Tables: documents, parents, chunks (embedding + full-text), ingestion_jobs

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================
-- documents: source file metadata, deduplicated by SHA-256
-- ============================================================
CREATE TABLE IF NOT EXISTS documents (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    path            TEXT NOT NULL,
    sha256          CHAR(64) NOT NULL UNIQUE,
    size_bytes      BIGINT NOT NULL,
    modified_at     TIMESTAMPTZ NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_documents_path ON documents(path);

-- ============================================================
-- parents: parent chunks for parent-child retrieval
-- ============================================================
CREATE TABLE IF NOT EXISTS parents (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id     UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    content         TEXT NOT NULL,
    token_count     INTEGER NOT NULL,
    char_start      INTEGER NOT NULL,
    char_end        INTEGER NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_parents_document_id ON parents(document_id);
CREATE INDEX IF NOT EXISTS idx_parents_content_fts ON parents USING GIN (to_tsvector('english', content));

-- ============================================================
-- chunks: child chunks for retrieval with embedding + full-text
-- ============================================================
CREATE TABLE IF NOT EXISTS chunks (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    parent_id           UUID NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
    content             TEXT NOT NULL,
    embedding           VECTOR(1024),
    token_count         INTEGER NOT NULL,
    char_start          INTEGER NOT NULL,
    char_end            INTEGER NOT NULL,
    embedding_model     TEXT,
    embedding_dim       INTEGER,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chunks_parent_id ON chunks(parent_id);
CREATE INDEX IF NOT EXISTS idx_chunks_content_fts ON chunks USING GIN (to_tsvector('english', content));
-- Vector index (HNSW) - created after data insertion for performance
-- CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cos_ops);

-- ============================================================
-- ingestion_jobs: job tracking with stage + error fields
-- ============================================================
-- Idempotent: CREATE TYPE has no IF NOT EXISTS, so guard it for re-apply
-- to an existing volume (scripts/apply_schema.py).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'ingestion_stage') THEN
        CREATE TYPE ingestion_stage AS ENUM (
            'scanning',
            'hashing',
            'parsing',
            'chunking',
            'embedding',
            'completed',
            'failed'
        );
    END IF;
END
$$;

CREATE TABLE IF NOT EXISTS ingestion_jobs (
    id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    stage               ingestion_stage NOT NULL DEFAULT 'scanning',
    status              TEXT NOT NULL DEFAULT 'running',
    error_message       TEXT,
    files_total         INTEGER NOT NULL DEFAULT 0,
    files_processed     INTEGER NOT NULL DEFAULT 0,
    files_deduped       INTEGER NOT NULL DEFAULT 0,
    chunks_created      INTEGER NOT NULL DEFAULT 0,
    started_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at        TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_stage ON ingestion_jobs(stage);
CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_started_at ON ingestion_jobs(started_at);

-- ============================================================
-- Verification
-- ============================================================
SELECT 'documents' as table_name, count(*) FROM documents
UNION ALL SELECT 'parents', count(*) FROM parents
UNION ALL SELECT 'chunks', count(*) FROM chunks
UNION ALL SELECT 'ingestion_jobs', count(*) FROM ingestion_jobs;