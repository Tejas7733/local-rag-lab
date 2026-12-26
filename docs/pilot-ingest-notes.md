# Pilot ingest notes (Issue #9)

Environment: Python 3.14.11, torch 2.11.0+cu128 (official cu128 index), CUDA available,
NVIDIA GeForce RTX 5060 Laptop GPU, embedder device `cuda` in `config/models.yaml` local
profile, model `Qwen/Qwen3-Embedding-0.6B` with 1024 dims (all chunks).

Pilot corpus staged outside repo (3 files copied from `C:\Users\Tejas\Documents\rag-corpus`,
never committed). DB `raglab` on `127.0.0.1:5432` only.

## First ingest (timed, real embedder only)

- Job `fe2487f7-19e0-4b07-a6d6-78b27eced72c`: completed, files_processed=3,
  files_deduped=0, chunks_created=983, wall time **53.11s** (model load + 983 chunks).
- Job `08d1fbf9-d8d6-4467-80ee-b1d609697232` (re-ingest same files): completed,
  files_processed=0, files_deduped=3, chunks_created=0, wall time **0.56s**.

| Document | Parents | Child chunks |
|---|---:|---:|
| `pgvector-readme.md` (dense technical) | 53 | 315 |
| `bigger-applications.md` (headings/lists) | 25 | 150 |
| `rag-paper.pdf` (long prose/PDF) | 87 | 518 |

All pilot chunks: embedding_model `Qwen/Qwen3-Embedding-0.6B`, embedding_dim 1024.

## Re-ingest dedupe proof (SHA-256)

Before re-ingest: documents=5 (2 pre-existing + 3 pilot), parents=165, chunks=983,
ingestion_jobs=6.
After re-ingest: documents=5, parents=165, chunks=983, ingestion_jobs=7; second job
reported files_deduped=3 and chunks_created=0. Per-doc counts unchanged
(53/315, 25/150, 87/518). Zero duplicate chunks.

## Verdict: 200-char child size is too small

- Child lengths are 131-200 (avg 199.8) for pgvector, 53-200 (avg 199.0) for
  bigger-applications, 79-200 (avg 199.8) for rag-paper; typical chunks are only ~23-33
  tokens, often fragments of a sentence or list item.
- Fixed 200-char windows cut mid-word/mid-markup. Concrete examples from stored chunks:
  pgvector child #0 ends `single-precision, half-precis`; bigger-applications child #0
  ends `**F`; rag-paper child #0 ends `Mike Lewis†, W` (author list split mid-name).
- 200-char children lose too much context for retrieval; next step (separate task) should
  evaluate larger child sizes (e.g. 400/600) with overlap or boundary-aware splitting.

## Child 600 test run (same 3 pilot docs)

- Cleaned pilot rows first: pilot documents/parents/chunks/jobs all 0 (pre-existing 2 test
  documents and 5 test jobs remain).
- Set `ChunkConfig` child_size=600, child_overlap=120; parent 1000/200 unchanged.
- Job `e69d5f8c-f08a-45c9-9276-efa40adddf23`: completed, files_processed=3,
  files_deduped=0, chunks_created=328, wall time **44.87s** on GPU (model load included).

| Document | Parents | Child chunks | Avg tokens/child |
|---|---:|---:|---:|
| `pgvector-readme.md` | 53 | 105 | 71.9 |
| `bigger-applications.md` | 25 | 50 | 80.2 |
| `rag-paper.pdf` | 87 | 173 | 80.3 |

Comparison with 200 run: 983 -> 328 chunks (-67%), wall 53.11s -> 44.87s, avg tokens
~26.1-29.2 -> ~71.9-80.3. Mid-word boundary cuts reduced in absolute count (702 mid-word
starts / 691 mid-word ends -> 229 / 237) but per-chunk boundary rate is still ~70%
(702/983 vs 229/328), so fixed-character slicing still cuts mid-word (first 600 chunks end
`quantizatio`, `know`). Markup noise and front-matter are unchanged (`#`, `**`, `/// note`,
tree code fence; PDF title/authors/abstract/ligatures).

## Issue #11: boundary-aware chunker + cleanup (same 3 pilot docs)

- Chunker: deterministic paragraph -> sentence -> word boundary selection; never cuts
  mid-word; parent 1000/200 and child 600/120 budgets unchanged; char offsets match text.
- Parser: markdown cleanup strips anchors `{#...}`, heading markers, link/emphasis markers,
  directives and code fences while keeping code block contents readable; YAML front-matter
  and PDF title/author block before `Abstract` are skipped.
- Cleaned pilot rows first (0/0/0/0), then GPU re-ingest job
  `e5b7d008-6624-42ed-9846-f1ee96588798`: completed, 350 chunks, wall **51.62s**.

| Document | Parents | Child chunks | Avg tokens/child |
|---|---:|---:|---:|
| `pgvector-readme.md` | 47 | 95 | 75.8 |
| `bigger-applications.md` | 25 | 51 | 74.4 |
| `rag-paper.pdf` | 96 | 204 | 70.2 |

- Boundary cut rate: **0/0 mid-word starts/ends (0.0%)** vs 600 baseline 229/237 (~70%
  per-chunk rate). No `{#`, `**`, or link syntax in stored samples; PDF starts at `Abstract`.
- Dedupe re-ingest job `580bcae8-983b-4149-813e-b6fdcd994c16`: 0.56s, files_deduped=3,
  chunks_created=0; before/after unchanged documents 5->5, parents 168->168, chunks 350->350.
- Tests: 46 passed; Ruff clean on touched files.
