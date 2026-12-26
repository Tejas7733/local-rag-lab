# HTML parser support notes (Issue #15)

Parser: stdlib `html.parser` only, no new dependency. `.html`/`.htm` now parse to
readable text via `parse_document`. Skips `script`, `style`, `nav`, `header`,
`footer`, `aside`, `form`, hidden elements, navigation roles/classes, and
prefers `<main>` or `id="docContent"` content roots when present. Headings keep
blank-line separation, list items emit `- `, and `<pre>` blocks preserve
whitespace/newlines for readable code.

Tests: 49 passed (`uv run pytest apps/api/tests -q --tb=short`, 66.48s).
Ruff clean on touched files:
`uv run ruff check apps/api/app/services/document_parser.py apps/api/tests/test_document_parser.py`.

## GPU full corpus ingest (real embedder only)

Environment: torch 2.11.0+cu128, CUDA available true, `RealEmbedder`
`Qwen/Qwen3-Embedding-0.6B`, 1024 dims, device `cuda:0`; chunker unchanged
(parent 1000/200, child 600/120). 25 manifest docs staged outside repo.

- Job `caa0e76f-53f0-4a62-a502-8a243e4d32eb`: **completed**, wall **51.99s**,
  files_total=25, files_processed=9 (HTML docs), files_deduped=16 (existing
  docs unchanged), chunks_created=481, error_message=null.
- Totals before: documents=27, parents=478, chunks=1005, jobs=9.
- Totals after: documents=27, parents=705, chunks=1486, jobs=10
  (+227 parents, +481 chunks). All 25/25 corpus docs now ingested; 2 pre-existing
  test docs (`duplicate.txt`, `subdir\doc2.md`) remain 0 chunks.
- All 1486 chunks: `Qwen/Qwen3-Embedding-0.6B`, embedding_dim 1024, non-null.

### 9 HTML per-doc counts

| Document | Parents | Chunks | Avg tokens |
|---|---:|---:|---:|
| `cloud-run/cloud-run-overview.html` | 23 | 52 | 72.8 |
| `cloud-run/connect-cloud-sql.html` | 76 | 161 | 56.3 |
| `cloud-run/deploying.html` | 55 | 117 | 74.8 |
| `cloud-run/environment-variables.html` | 22 | 46 | 73.2 |
| `google-adk/adk-docs-home.html` | 13 | 26 | 67.1 |
| `postgres/full-text-search.html` | 1 | 2 | 66.5 |
| `postgres/indexes.html` | 1 | 2 | 64.0 |
| `postgres/textsearch-controls.html` | 30 | 64 | 67.0 |
| `postgres/textsearch-indexes.html` | 6 | 11 | 74.5 |

### Sample chunks (3 HTML docs; Qwen/Qwen3-Embedding-0.6B, 1024 dims)

- `cloud-run\cloud-run-overview.html` (89 tok): "What is Cloud Run / Cloud Run is
  a fully managed application platform for running your code, function, or
  container on top of Google's highly scalable infrastructure. / You can deploy
  code written in any programming language on Cloud Run if you can build a
  container image from it..."
- `google-adk\adk-docs-home.html` (97 tok): "Agent intelligence you can control.
  / The right intelligence at every step. Code where it counts, models where you
  need them, and people where it matters. / Get started / Follow
  adk.dev/setup.md / Read the docs / Combine autonomous agents, deterministic
  workflow logic, the right models, and human input to help your teams get..."
- `postgres\textsearch-controls.html` (91 tok): "12.3. Controlling Text Search # /
  12.3.1. Parsing Documents / 12.3.2. Parsing Queries / 12.3.3. Ranking Search
  Results / 12.3.4. Highlighting Results / To implement full text searching
  there must be a function to create a tsvector from a document and a tsquery
  from a user query..."

Noise check on HTML chunks: 0 matches for `Skip to main`, `Send feedback`,
`Copyright`, `<script`, `devsite-header`, `window.`, `Documentation →`.

## Dedupe re-run proof

- Job `bba3b5d4-fafc-4c49-b4f4-21217852d0eb`: completed, wall **0.56s**,
  files_total=25, files_processed=0, files_deduped=25, chunks_created=0,
  error_message=null.
- Before: documents=27, parents=705, chunks=1486, jobs=10.
- After: documents=27, parents=705, chunks=1486, jobs=11.
- Zero duplicate chunks/rows added; all document/parent/chunk counts unchanged.
