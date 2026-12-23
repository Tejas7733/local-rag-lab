"""Pytest configuration for async tests on Windows."""
import asyncio
import sys

import pytest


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