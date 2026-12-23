"""Tests for health check endpoints."""

import pytest
from app.main import app
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_health_check() -> None:
    """Test basic health check endpoint returns 200 OK."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert data["database"] == "not_checked"


@pytest.mark.asyncio
async def test_readiness_check() -> None:
    """Test readiness check endpoint."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/health/ready")

    # Readiness check may fail if database is not running (expected in test env)
    # We just verify the endpoint exists and returns appropriate status codes
    assert response.status_code in (200, 503)
    data = response.json()
    # Handle both success and error response formats
    if "detail" in data:
        data = data["detail"]
    assert "status" in data
    assert "version" in data
    assert "database" in data


@pytest.mark.asyncio
async def test_detailed_health_check() -> None:
    """Test detailed health check endpoint."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/health/detailed")

    # Detailed health check may fail if database is not running
    assert response.status_code in (200, 503)
    data = response.json()
    # Handle both success and error response formats
    if "detail" in data:
        data = data["detail"]
    assert "status" in data
    assert "version" in data
    assert "database" in data
