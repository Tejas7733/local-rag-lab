"""Entry point for running the API server."""

import asyncio
import contextlib
import sys

# Configure event loop policy for Windows compatibility with psycopg
# Must be set BEFORE any event loop is created or any async code runs
if sys.platform == "win32":
    with contextlib.suppress(Exception):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import uvicorn

from app.core.config import settings

if __name__ == "__main__":
    # Use asyncio event loop (SelectorEventLoop) on Windows for psycopg compatibility
    config = uvicorn.Config(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level="debug" if settings.debug else "info",
        loop="asyncio",  # Use asyncio event loop instead of uvloop
    )
    server = uvicorn.Server(config)
    server.run()
