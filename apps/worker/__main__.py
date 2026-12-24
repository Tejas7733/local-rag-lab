"""CLI entrypoint for the ingestion worker.

Run once:    uv run -m apps.worker --once
Run forever: uv run -m apps.worker
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Psycopg (async) requires a SelectorEventLoop on Windows; match the test policy.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# Make `apps/api` importable as the `app` package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))

from app.core.config import settings  # noqa: E402
from app.services.ingest_worker import IngestWorker  # noqa: E402


async def main() -> None:
    worker = IngestWorker(settings.corpus_path)
    once = "--once" in sys.argv
    if once:
        await worker.run_once()
    else:
        await worker.run_forever()


if __name__ == "__main__":
    asyncio.run(main())
