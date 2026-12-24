"""Pytest configuration for async tests on Windows."""
import asyncio
import contextlib
import os
import sys
from urllib.parse import urlparse

# Tests run against a dedicated test database, never the app database.
os.environ["DATABASE_URL"] = "postgresql://postgres:postgres@127.0.0.1:5432/raglab_test"

import pytest
from app.db.session import db


@pytest.fixture(autouse=True)
async def clean_db_tables():
    """Truncate tables written by tests, but only on the test database."""
    database = urlparse(db._dsn).path.rsplit("/", 1)[-1]
    if "test" not in database:
        return
    async with db.transaction() as conn:
        await conn.execute("TRUNCATE TABLE documents, ingestion_jobs CASCADE")


def pytest_configure(config):
    """Configure pytest with asyncio settings."""
    # Set event loop policy for Windows before any tests run
    if sys.platform == "win32":
        with contextlib.suppress(Exception):
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture(scope="session")
def event_loop_policy():
    """Return the event loop policy for the test session."""
    if sys.platform == "win32":
        return asyncio.WindowsSelectorEventLoopPolicy()
    return asyncio.DefaultEventLoopPolicy()
