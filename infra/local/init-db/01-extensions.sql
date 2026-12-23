-- Enable required extensions for RAG Lab
-- This runs automatically on first container startup

-- pgvector for vector similarity search
CREATE EXTENSION IF NOT EXISTS vector;

-- pg_trgm for trigram similarity (fuzzy text search)
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- uuid-ossp for UUID generation
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Verify extensions are installed
SELECT extname, extversion FROM pg_extension WHERE extname IN ('vector', 'pg_trgm', 'uuid-ossp');