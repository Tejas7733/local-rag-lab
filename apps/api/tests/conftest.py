"""Pytest configuration for async tests on Windows."""
import asyncio
import sys

import pytest
from app.db.session import db


@pytest.fixture(autouse=True)
async def clean_db_tables():
    """Truncate tables written by tests so state doesn't leak between runs."""
    async with db.transaction() as conn:
        await conn.execute("TRUNCATE TABLE documents, ingestion_jobs CASCADE")


def pytest_configure(config):
    """Configure pytest with asyncio settings."""
    # Set event loop policy for Windows before any tests run
    if sys.platform == "win32":
        try:
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        except Exception:
            pass


@pytest.fixture(scope="session")
def event_loop_policy():
    """Return the event loop policy for the test session."""
    if sys.platform == "win32":
        return asyncio.WindowsSelectorEventLoopPolicy()
    return asyncio.DefaultEventLoopPolicy()
