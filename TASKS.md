# Task Board — Local RAG Lab

Single source of truth for tasks. Agents (OpenCode+Qwen locally, Muse as reviewer/planner) read this board + the linked issue before starting work. Tejas supervises; nothing merges without his approval.

## How we work

1. **Planner (Muse)** breaks work into tasks below, each with a linked GitHub issue containing context, scope, and acceptance criteria.
2. **Coder (OpenCode + Qwen4 local)** picks the top `Ready` task, reads the issue + `AGENTS.md`, implements on a branch named `task/<issue-number>-<slug>`, opens a PR referencing the issue.
3. **Reviewer (Muse)** reviews the PR file-by-file: summary, critical check, explanation, risks. Requests changes or approves.
4. **Tejas** merges. Board + issue status updated after merge.
5. One task in progress at a time. Private documents/code context stay local; cloud models only for non-private help.

## Board

### Backlog
- [ ] Ingestion: document loaders (PDF/Markdown/text)
- [ ] Chunking strategies + comparison harness
- [ ] Embedding pipeline (Qwen3-Embedding-0.6B, CPU) + pgvector schema
- [ ] Hybrid retrieval: dense + Postgres FTS + RRF fusion
- [ ] Reranking: bge-reranker-v2-m3 top-20
- [ ] Generation: grounded answers, [C1] citations, abstention thresholds
- [ ] Evals: golden set 50-100 questions, Langfuse tracing + metrics
- [ ] React UI: chat with source citations
- [ ] RAGFlow benchmark on same corpus/questions + comparison write-up
- [ ] GCP adapters: Cloud Run, AlloyDB, Vertex AI

### Ready
- [ ] Day 0: repo shape, IDE setup, Docker pgvector, FastAPI health endpoint (see issue)

### In progress
- (none)

### In review
- (none)

### Done
- [x] Repo created, README with architecture/stack/roadmap
- [x] Model-swap strategy + config starter (roles/profiles, eval gate)
- [x] Qwen4 fit research + recommended local stack

## Rules for agents

- Read `AGENTS.md` and the task issue before writing code.
- Local-first, zero recurring cost by default. No paid APIs without Tejas approving.
- Code never names a model directly; use roles from `config/models.yaml`.
- Retrieval changes require eval results on the golden set.
- Small PRs, one task per PR, tests for new logic.
- Never commit secrets, API keys, or private documents.

## CURRENT: Session 2B — Issue #6
Branch: task/6-2b-worker-chunking-embeddings
Bug: worker loop claim one job, parse→chunk→embed→store, fail-continue, empty queue exit
Files: ingest_worker.py, storage.py, ingest_scanner.py, test_ingest_worker.py, config.py, test_embedder.py
Done: tests green, Ruff clean, pushed task/6-2b-worker-chunking-embeddings
Next: 2C retrieval