# AGENTS.md — instructions for coding agents

You are implementing tasks for the Local RAG Lab. Tejas supervises; Muse plans and reviews.

## Before you start
1. Read `TASKS.md` (board + workflow) and the GitHub issue for your task.
2. Read `README.md` for architecture and stack.
3. Work on branch `task/<issue-number>-<slug>`. One task per PR.

## Handoff workflow (no copy-paste)
GitHub is the shared memory between Tejas, the implementing agent, and Muse the reviewer. Nobody pastes code, diffs, or long agent reports into chat.

1. **Task spec = GitHub Issue.** Read the issue yourself; do not ask Tejas to paste it. If acceptance criteria are missing or contradictory, comment on the issue and stop.
2. **Branch early, push early.** Create `task/<issue-number>-<slug>`, make the first small commit, push it, and open a **draft PR** linked with `Closes #<issue-number>`. Keep pushing to the same branch as you work; the PR updates itself.
3. **PR description is your report.** Use the PR template: what changed, why, exact verification commands and their real results, eval results if retrieval/prompts changed, blockers, reviewer notes. Never claim a check you did not run; if a tool is missing or broken, say so in Blockers instead of faking verification.
4. **Review happens on the PR.** Muse reads the diff on GitHub and leaves review comments on the exact lines. Tejas will tell you only: "Fix the review comments on PR #N and push."
5. **Fixing review comments:** read every unresolved comment on the PR, fix them on the same branch, push, and reply on each comment with what changed. Do not open a second PR for fixes.
6. **Tejas merges.** Never merge your own PR, never push directly to `main`, and never force-push a branch that is under review without saying so on the PR.
7. **Unpushed work does not exist for the reviewer.** If it is not pushed, Muse cannot see it. Push = handoff.

Tejas's whole typing per task should be about three short lines: implement the issue, ask Muse to review the PR, ask the agent to fix the comments.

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

## Context discipline (32K local model)
- Read only files named in issue/TASKS. Max 3 reads before first test run.
- Run failing test first, then read code.
- Report max 10 lines, no code dumps.
- Context 50% = checkpoint comment on issue, stop, new session.
- Never rely on compaction.
