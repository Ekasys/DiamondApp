"""Tests for /api/analytics endpoints."""

import pytest
from unittest.mock import patch, AsyncMock


@pytest.mark.asyncio
async def test_regression_candidates(client, sample_regression_candidates):
    """GET /api/analytics/expected-stats/regression-candidates returns data."""
    with patch(
        "src.services.analytics_service.get_regression_candidates",
        new_callable=AsyncMock,
    ) as mock_svc:
        mock_svc.return_value = sample_regression_candidates
        response = await client.get(
            "/api/analytics/expected-stats/regression-candidates?season_year=2024"
        )
    assert response.status_code == 200
    data = response.json()
    assert "overperformers" in data
    assert "underperformers" in data
    assert data["season_year"] == 2024


@pytest.mark.asyncio
async def test_regression_candidates_with_threshold(client, sample_regression_candidates):
    """GET regression-candidates with custom threshold passes parameter."""
    with patch(
        "src.services.analytics_service.get_regression_candidates",
        new_callable=AsyncMock,
    ) as mock_svc:
        mock_svc.return_value = sample_regression_candidates
        response = await client.get(
            "/api/analytics/expected-stats/regression-candidates"
            "?season_year=2024&threshold=0.05&min_pa=200"
        )
    assert response.status_code == 200
    mock_svc.assert_called_once()


@pytest.mark.asyncio
async def test_pitch_arsenal(client, sample_pitch_arsenal):
    """GET /api/analytics/pitch-arsenal/{player_id} returns pitch data."""
    with patch(
        "src.services.analytics_service.get_pitch_arsenal",
        new_callable=AsyncMock,
    ) as mock_svc:
        mock_svc.return_value = sample_pitch_arsenal
        response = await client.get(
            "/api/analytics/pitch-arsenal/477132?season_year=2024"
        )
    assert response.status_code == 200
    data = response.json()
    assert data["player_id"] == 477132
    assert len(data["pitches"]) == 2
    assert data["pitches"][0]["pitch_type"] == "FF"


@pytest.mark.asyncio
async def test_pitch_arsenal_not_found(client):
    """GET /api/analytics/pitch-arsenal/{player_id} returns 404 when no data."""
    with patch(
        "src.services.analytics_service.get_pitch_arsenal",
        new_callable=AsyncMock,
    ) as mock_svc:
        mock_svc.return_value = None
        response = await client.get(
            "/api/analytics/pitch-arsenal/999999?season_year=2024"
        )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_arsenal_leaderboard(client):
    """GET /api/analytics/pitch-arsenal-leaderboard/{pitch_type} returns list."""
    mock_entries = [
        {"player_id": 1, "pitch_count": 500, "avg_velocity": 95.0,
         "avg_spin_rate": 2400, "whiff_pct": 35.0, "xwoba_against": 0.250}
    ]
    with patch(
        "src.services.analytics_service.get_arsenal_leaderboard",
        new_callable=AsyncMock,
    ) as mock_svc:
        mock_svc.return_value = mock_entries
        response = await client.get(
            "/api/analytics/pitch-arsenal-leaderboard/FF?season_year=2024"
        )
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 1


@pytest.mark.asyncio
async def test_team_trends_endpoint(client, sample_team_trends):
    """GET /api/analytics/team-trends returns team trend data."""
    with patch(
        "src.services.analytics_service.get_all_team_trends",
        new_callable=AsyncMock,
    ) as mock_svc:
        mock_svc.return_value = sample_team_trends
        response = await client.get("/api/analytics/team-trends")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert data[0]["team_name"] == "Los Angeles Dodgers"
    assert data[0]["wins_last_10"] == 7


@pytest.mark.asyncio
async def test_team_trend_single(client):
    """GET /api/analytics/team-trends/{team_id} returns single team trend."""
    mock_trend = {
        "team_id": 119,
        "team_name": "Los Angeles Dodgers",
        "wins_last_10": 7,
        "losses_last_10": 3,
        "streak_type": "W",
        "streak_count": 4,
        "run_diff_last_10": 18,
        "home_record_wins": 42,
        "home_record_losses": 20,
        "away_record_wins": 38,
        "away_record_losses": 25,
        "division_wins": 30,
        "division_losses": 15,
        "avg_runs_scored_last_30": 5.2,
        "avg_runs_allowed_last_30": 3.8,
    }
    with patch(
        "src.services.analytics_service.get_team_trend",
        new_callable=AsyncMock,
    ) as mock_svc:
        mock_svc.return_value = mock_trend
        response = await client.get("/api/analytics/team-trends/119")
    assert response.status_code == 200
    data = response.json()
    assert data["team_id"] == 119


@pytest.mark.asyncio
async def test_team_trend_not_found(client):
    """GET /api/analytics/team-trends/{team_id} returns 404 when not found."""
    with patch(
        "src.services.analytics_service.get_team_trend",
        new_callable=AsyncMock,
    ) as mock_svc:
        mock_svc.return_value = None
        response = await client.get("/api/analytics/team-trends/0")
    assert response.status_code == 404
