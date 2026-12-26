# Local RAG Lab

A local-first, evaluation-driven Retrieval-Augmented Generation (RAG) system built to investigate chunking, embeddings, hybrid retrieval, reranking, and grounded generation — running entirely on a personal machine, with clean adapters to scale to GCP later.

## Why this project

- Learn RAG internals by building them, not by wiring a black-box framework
- Measure quality with a golden question set and Langfuse evals (faithfulness, citation accuracy, abstention)
- Keep every model swappable: local today, cloud tomorrow, no code changes
- Zero recurring cost: free/local models first, GCP-style architecture for later scaling

## Architecture

![Local-First RAG Lab system design](docs/architecture.svg)

Green components are built and merged; amber components are planned. Ingestion is idempotent end to end: re-running the same document creates no duplicate documents or chunks, and a corrupt file fails its own job without stopping the worker.

```
React (web UI)
    │
FastAPI (API + deterministic retrieval pipeline)
    │
Google ADK agents (thin orchestration layer)
    ├── Hybrid retrieval: pgvector (dense) + Postgres FTS (sparse) → RRF fusion
    ├── Reranking: cross-encoder reranker, top-k refinement
    └── Generation: grounded answers with [C1]-style citations + abstention
    │
PostgreSQL + pgvector (chunks, embeddings, metadata)
```

Parent-child chunking: small child chunks for retrieval precision, parent context for generation. Citations are validated in code; the system abstains when retrieval confidence is low instead of hallucinating.

## Tech stack

| Layer | Choice |
|---|---|
| Frontend | React |
| Backend | Python, FastAPI, Pydantic |
| Agents | Google ADK (thin, deterministic pipeline first) |
| Vector store | PostgreSQL + pgvector |
| Embeddings | Qwen3-Embedding-0.6B (local, CPU) |
| Reranker | bge-reranker-v2-m3 (local, CPU) |
| Generator (local) | Qwen4-35B-A3B Compact via Strata (OpenAI-compatible API) |
| Evals | Langfuse, golden set of 50–100 questions incl. unanswerable |
| Infra (local) | Docker Compose |
| Infra (later) | GCP Cloud Run + Cloud SQL/AlloyDB + Vertex AI via adapters |

## Model swapping

Code never names a model. Roles (`generator`, `embedder`, `reranker`, `judge`) are resolved from `config/models.yaml` profiles:

- `local` — Qwen4 via Strata + local embedder/reranker (default, free, private)
- `hybrid` — local retrieval, cloud generation
- `nvidia` — NVIDIA NIM models (Nemotron 3 Ultra, Kimi K3.1 Pro)
- `gcp` — Vertex AI / Gemini

Swap = config edit + eval gate. A new model becomes default only after beating the incumbent on the golden set. Private documents never fall back to cloud providers. Changing the embedder means re-indexing (dual-index migration with shadow eval).

## Roadmap

- [x] Day 0: repo + IDE setup, monorepo shape, Docker pgvector, FastAPI health endpoint
- [x] Ingestion: document loaders, chunking strategies, embedding pipeline
- [ ] Retrieval: hybrid search + RRF, reranking, citation mapping
- [ ] Generation: grounded answers, abstention thresholds, structured outputs
- [ ] Evals: golden set, Langfuse tracing, faithfulness/citation/abstention metrics
- [ ] UI: React chat with source citations
- [ ] Benchmark: same corpus/questions vs RAGFlow, comparison write-up
- [ ] Cloud path: GCP adapters (Cloud Run, AlloyDB, Vertex AI)

## Status

🚧 In active development — ingestion pipeline merged (Session 2B, 40/40 tests); corpus ingestion and hybrid retrieval next.
