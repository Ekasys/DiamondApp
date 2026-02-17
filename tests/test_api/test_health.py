"""Tests for health endpoint."""

import pytest


@pytest.mark.asyncio
async def test_health_endpoint(client):
    """GET /health returns 200 with ok status."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_health_returns_json(client):
    """GET /health returns application/json content type."""
    response = await client.get("/health")
    assert response.headers["content-type"] == "application/json"
