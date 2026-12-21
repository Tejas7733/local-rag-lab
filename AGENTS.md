# AGENTS.md — instructions for coding agents

You are implementing tasks for the Local RAG Lab. Tejas supervises; Muse plans and reviews.

## Before you start
1. Read `TASKS.md` (board + workflow) and the GitHub issue for your task.
2. Read `README.md` for architecture and stack.
3. Work on branch `task/<issue-number>-<slug>`. One task per PR.

## Project rules
- Local-first, zero recurring cost. Free/local models by default; no paid API calls.
- Private documents and their contents never leave the machine. No cloud fallback for private data.
- Models are swappable: code uses roles (`generator`, `embedder`, `reranker`, `judge`) resolved from `config/models.yaml` profiles (`local`/`hybrid`/`nvidia`/`gcp`). Never hardcode a model name or provider URL in application code.
- Deterministic retrieval pipeline first; LLM mainly for synthesis. Keep ADK layer thin.
- Citations use [C1]-style IDs mapped and validated in code. Abstain when retrieval confidence is low.
- Changing the embedder means re-indexing: store embedding model/dims/version with every chunk.
- Retrieval or prompt changes must include golden-set eval results (Langfuse) in the PR description.

## Stack
- Backend: Python 3.12+, FastAPI, Pydantic, uv for dependencies, Ruff for lint/format.
- Frontend: React + TypeScript, ESLint + Prettier.
- Data: PostgreSQL + pgvector (Docker Compose locally).
- Local models: Qwen4-35B-A3B Compact via Strata (OpenAI-compatible, http://127.0.0.1:8080/v1), Qwen3-Embedding-0.6B (CPU), bge-reranker-v2-m3 (CPU).

## Repo shape
- `apps/web` React UI · `apps/api` FastAPI + ADK layer · `apps/worker` ingestion
- `packages/shared` shared schemas · `infra/local` Docker Compose · `infra/gcp` future GCP skeleton
- `evals` golden set + experiments · `docs` architecture/privacy/cost/migration notes

## Done means
- Acceptance criteria in the issue are met, tests pass, lint clean.
- PR description: what changed, why, how verified, eval results if retrieval/prompt touched.
- No secrets, API keys, or private documents committed. `.env` stays local; `.env.example` holds names only.
