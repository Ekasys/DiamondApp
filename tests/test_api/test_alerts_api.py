"""Tests for /api/alerts endpoints."""

import pytest
from unittest.mock import patch, AsyncMock


@pytest.mark.asyncio
async def test_get_regression_alerts(client, sample_alerts_summary):
    """GET /api/alerts/regression returns alerts summary."""
    with patch(
        "src.services.alerts_service.get_alerts", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = sample_alerts_summary
        response = await client.get("/api/alerts/regression?season_year=2024")
    assert response.status_code == 200
    data = response.json()
    assert data["total_alerts"] == 2
    assert "alerts" in data
    assert data["high_count"] == 1
    assert data["medium_count"] == 1


@pytest.mark.asyncio
async def test_get_regression_alerts_with_severity_filter(client, sample_alerts_summary):
    """GET /api/alerts/regression?severity=high filters alerts."""
    with patch(
        "src.services.alerts_service.get_alerts", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = sample_alerts_summary
        response = await client.get(
            "/api/alerts/regression?season_year=2024&severity=high"
        )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_get_regression_alerts_with_category_filter(client, sample_alerts_summary):
    """GET /api/alerts/regression?category=batting_woba filters by category."""
    with patch(
        "src.services.alerts_service.get_alerts", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = sample_alerts_summary
        response = await client.get(
            "/api/alerts/regression?season_year=2024&category=batting_woba"
        )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_get_player_regression_alerts(client, sample_alerts_summary):
    """GET /api/alerts/regression/player/{id} returns player-specific alerts."""
    with patch(
        "src.services.alerts_service.get_player_alerts", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = sample_alerts_summary
        response = await client.get(
            "/api/alerts/regression/player/1?season_year=2024"
        )
    assert response.status_code == 200
    data = response.json()
    assert data["season_year"] == 2024
    assert "alerts" in data


@pytest.mark.asyncio
async def test_get_regression_alerts_default_params(client, sample_alerts_summary):
    """GET /api/alerts/regression uses default season_year when not specified."""
    with patch(
        "src.services.alerts_service.get_alerts", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = sample_alerts_summary
        response = await client.get("/api/alerts/regression")
    assert response.status_code == 200
