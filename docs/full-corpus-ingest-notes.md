# Full corpus ingest notes (Issue #13)

Environment: Python 3.14.11, torch 2.11.0+cu128, CUDA available (RTX 5060 Laptop GPU),
`RealEmbedder` from `config/models.yaml` local profile (`Qwen/Qwen3-Embedding-0.6B`,
1024 dims, device `cuda`, runtime device `cuda:0`). `FakeEmbedder` not used.
Chunker: boundary-aware, parent 1000/200, child 600/120 unchanged.

Corpus: 25 files listed in `C:\Users\Tejas\Documents\rag-corpus\manifest.csv`,
staged to a temp folder outside the repo (not committed) so non-document files in
the corpus folder (`.gitkeep`, `README.md`, `manifest.csv`, `download-corpus.ps1`,
`seed-questions.md`) are not ingested. DB `raglab` on `127.0.0.1:5432` only.

## First full ingest (timed, real embedder on CUDA only)

- Job `06aae411-ea63-4e13-b6f1-4d479de902a3`: completed, files_total=25,
  files_processed=22, files_deduped=3, chunks_created=655, wall **48.25s**
  (includes model load).
- 3 pilot docs deduped by SHA-256 with existing chunks unchanged:
  `fastapi/bigger-applications.md`, `pgvector/pgvector-readme.md`,
  `rag-concepts/rag-paper.pdf` (paths updated to manifest-relative paths).
- Totals before: documents=5 (2 pre-existing test docs + 3 pilot), parents=168, chunks=350, jobs=7.
- Totals after: documents=27 (25 corpus + 2 pre-existing test docs), parents=478,
  chunks=1005, jobs=8.
- 13 new docs stored: 310 new parents, 655 new child chunks. All 1005 chunks:
  embedding_model `Qwen/Qwen3-Embedding-0.6B`, embedding_dim 1024, non-null embeddings.

### Per-document counts (25 corpus docs)

| Document | Parents | Chunks | Avg tokens | Status |
|---|---:|---:|---:|---|
| `cloud-run/cloud-run-overview.html` | 0 | 0 | 0.0 | failed: unsupported .html |
| `cloud-run/connect-cloud-sql.html` | 0 | 0 | 0.0 | failed: unsupported .html |
| `cloud-run/deploying.html` | 0 | 0 | 0.0 | failed: unsupported .html |
| `cloud-run/environment-variables.html` | 0 | 0 | 0.0 | failed: unsupported .html |
| `fastapi/bigger-applications.md` | 25 | 51 | 74.4 | deduped (pilot) |
| `fastapi/docker-deployment.md` | 35 | 74 | 77.8 | ingested |
| `fastapi/first-steps.md` | 17 | 33 | 69.7 | ingested |
| `fastapi/path-params.md` | 10 | 21 | 73.5 | ingested |
| `fastapi/query-params.md` | 6 | 11 | 79.5 | ingested |
| `fastapi/request-body.md` | 9 | 16 | 81.4 | ingested |
| `fastapi/testing.md` | 6 | 13 | 79.9 | ingested |
| `google-adk/adk-docs-home.html` | 0 | 0 | 0.0 | failed: unsupported .html |
| `google-adk/adk-python-readme.md` | 11 | 27 | 55.9 | ingested |
| `langfuse/datasets.md` | 30 | 64 | 65.2 | ingested |
| `langfuse/evaluation-overview.md` | 9 | 20 | 48.2 | ingested |
| `langfuse/observability-overview.md` | 8 | 17 | 63.3 | ingested |
| `langfuse/prompt-management.md` | 5 | 10 | 73.9 | ingested |
| `pgvector/pgvector-readme.md` | 47 | 95 | 75.8 | deduped (pilot) |
| `postgres/full-text-search.html` | 0 | 0 | 0.0 | failed: unsupported .html |
| `postgres/indexes.html` | 0 | 0 | 0.0 | failed: unsupported .html |
| `postgres/textsearch-controls.html` | 0 | 0 | 0.0 | failed: unsupported .html |
| `postgres/textsearch-indexes.html` | 0 | 0 | 0.0 | failed: unsupported .html |
| `rag-concepts/colbert-paper.pdf` | 87 | 183 | 74.5 | ingested |
| `rag-concepts/dpr-paper.pdf` | 77 | 166 | 77.5 | ingested |
| `rag-concepts/rag-paper.pdf` | 96 | 204 | 70.2 | deduped (pilot) |

Pre-existing test rows `duplicate.txt` and `subdir\doc2.md` remain with 0 parents/0 chunks.

### Failures

9 files failed with `Unsupported file type: .html` (parser currently supports
`.md`, `.txt`, `.pdf`): all 4 `cloud-run/*.html`, `google-adk/adk-docs-home.html`,
and all 4 `postgres/*.html`. They have document rows with 0 parents/chunks.
16 supported docs (13 new + 3 existing pilot) are ingested.

### Sample chunks (3 different docs, all Qwen/Qwen3-Embedding-0.6B, 1024 dims)

- `fastapi\first-steps.md` (74 tok): "First Steps / The simplest FastAPI file could
  look like this: / {* ../../docs_src/first_steps/tutorial001.py *} / Copy that to a
  file main.py. / FastAPI has an official extension for VS Code (and Cursor), which
  provides a lot of features, including a path operation explorer..."
- `langfuse\datasets.md` (67 tok): "Datasets / A dataset is a collection of inputs
  and expected outputs and is used to test your application. UI-based, SDK-based,
  and OpenTelemetry experiments can all use Langfuse Datasets. / Langfuse Dataset
  View / Why use datasets? / - Create test cases for your application with real
  production..."
- `rag-concepts\dpr-paper.pdf` (65 tok): "Abstract / Open-domain question answering
  relies on ef- / ﬁcient passage retrieval to select candidate / contexts, where
  traditional sparse vector space / models, such as TF-IDF or BM25, are the de /
  facto method. In this work, we show that / retrieval can be practically
  implemented us- / ing dense representation..."

## Dedupe re-run proof

- Job `73201449-4aab-49ba-9d85-09c9328dd509`: failed/completed stage, 25 total,
  files_processed=9 (same 9 unsupported .html errors retried because they have 0
  chunks), files_deduped=16, chunks_created=0, wall **0.17s**.
- Before re-run: documents=27, parents=478, chunks=1005, jobs=8.
- After re-run: documents=27, parents=478, chunks=1005, jobs=9.
- Zero new chunks; all counts unchanged (only ingestion_jobs incremented).

## Full-text indexes (verified present for hybrid retrieval)

- `idx_chunks_content_fts` on `chunks`: GIN (`to_tsvector('english', content)`)
- `idx_parents_content_fts` on `parents`: GIN (`to_tsvector('english', content)`)
