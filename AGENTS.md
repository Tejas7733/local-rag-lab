# AGENTS.md — local-rag-lab (slim, replaces old file)
Tejas supervises, Bhai plans/reviews, OpenCode executes. One task per PR.

## Start every session
1. Read `.checkpoint.md` + `REPO_MAP.md`. Do NOT read README.md.
2. Task = GitHub issue (executable spec: files+lines, exact command, acceptance).
   Unclear/missing acceptance: comment on issue, stop. Bhai fixes the spec.
3. CURRENT only: `grep -A 8 "^## CURRENT" TASKS.md`. Never whole TASKS.md.
4. Branch `task/<issue>-<slug>`, push early, draft PR `Closes #<issue>`.

## Context discipline (32K local model, compaction OFF)
- Test first, then code. Grep before read. Max 3 reads, named files/lines only.
- Tool diet: `| tail -30`, `sed -n '80,120p'`, `git diff --stat` first.
- One bug / one file / one session. Prompt from Bhai is the scope; no exploration.
- Stop at 40% context or 2 failures: checkpoint on issue (done/remains/next/sha).
- Report max 10 lines, real command results only. Reasoning low if mechanical.
- Subagents: parallel independent only, max 3 files, return max 10 lines.

## Project rules
- Local-first, zero recurring cost, free/local models, no paid APIs.
- Private docs never leave the machine. No cloud fallback for private data.
- Models by role (`generator/embedder/reranker/judge`) from `config/models.yaml`.
  Never hardcode model name/provider URL in app code.
- Deterministic retrieval first, LLM for synthesis, ADK layer thin.
- Citations `[C1]` mapped/validated in code. Abstain on low confidence.
- Embedder change = re-index; store model/dims/version per chunk.
- Retrieval/prompt changes: golden-set eval (Langfuse) results in PR.

## Stack / repo shape
- Python 3.12+, FastAPI, Pydantic, uv, Ruff. React+TS frontend.
- Postgres+pgvector, Docker Compose, DB on 127.0.0.1 only, official images.
- Local: Qwen4-35B-A3B via Strata 127.0.0.1:8080, embedding/reranker CPU.
- `apps/web` UI · `apps/api` API · `apps/worker` ingestion ·
  `packages/shared` · `infra/local` · `infra/gcp` · `evals` · `docs`

## Commands
- Preflight: `powershell -ExecutionPolicy Bypass -File scripts\preflight.ps1`
- Tests: `uv run pytest <path> -q --tb=short 2>&1 | tail -30`
- Lint: `uv run ruff check apps/api` · Map: `python scripts/repo_map.py`
- Docker: `docker compose -f infra/local/docker-compose.yml up -d` / `down` (never `-v`)

## Done means
- Acceptance met, tests pass, Ruff clean, exact commands+results in PR body.
- Review on PR lines; fix on same branch, reply per comment, no second PR.
- Tejas merges. Never merge own PR, push main, or force-push under review silently.
- No secrets/keys/private docs committed. `.env` local, `.env.example` names only.
- Unpushed work does not exist for the reviewer. Push = handoff.
