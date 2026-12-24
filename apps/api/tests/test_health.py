"""Tests for health check endpoints."""

import pytest
from unittest.mock import patch
from app.main import app
from httpx import ASGITransport, AsyncClient


@pytest.mark.asyncio
async def test_health_check() -> None:
    """Test basic health check endpoint returns 200 OK (no DB check)."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert data["database"] == "not_checked"


@pytest.mark.asyncio
async def test_readiness_check_without_db() -> None:
    """Test readiness check returns 503 when database is unavailable."""
    with patch("app.api.health.db.connection") as mock_connection:
        mock_connection.side_effect = Exception("db unavailable")
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/health/ready")

    # Without database, readiness check should return 503
    assert response.status_code == 503
    data = response.json()
    assert "detail" in data
    detail = data["detail"]
    assert detail["status"] == "not_ready"
    assert "version" in detail
    assert detail["database"] == "disconnected"


@pytest.mark.asyncio
async def test_detailed_health_check_without_db() -> None:
    """Test detailed health check returns 503 when database is unavailable."""
    with patch("app.api.health.db.connection") as mock_connection:
        mock_connection.side_effect = Exception("db unavailable")
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/health/detailed")

    # Without database, detailed check should return 503
    assert response.status_code == 503
    data = response.json()
    assert "detail" in data
    detail = data["detail"]
    assert detail["status"] == "degraded"
    assert "version" in detail
    assert detail["database"] == "disconnected"
