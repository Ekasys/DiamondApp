"""Tests for web page routes (HTML responses)."""

from datetime import date

import pytest
from unittest.mock import patch, AsyncMock


@pytest.mark.asyncio
async def test_home_page(client, sample_game):
    """GET / returns HTML page with today's games."""
    from src.schemas.game import GameDetailResponse

    mock_game = GameDetailResponse(**sample_game)
    with patch(
        "src.services.game_service.get_games_for_date", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = [mock_game]
        response = await client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_teams_page(client, sample_team):
    """GET /teams returns HTML page listing teams."""
    from src.schemas.team import TeamResponse

    mock_team = TeamResponse(**sample_team)
    with patch(
        "src.services.team_service.get_all_teams", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = [mock_team]
        response = await client.get("/teams")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_analytics_hub_page(client):
    """GET /analytics returns the analytics hub HTML page."""
    response = await client.get("/analytics")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_predictions_page(client):
    """GET /predictions returns HTML page."""
    with patch(
        "src.db.repositories.prediction_repo.get_predictions_by_date",
        new_callable=AsyncMock,
    ) as mock_repo:
        mock_repo.return_value = []
        response = await client.get("/predictions")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_game_detail_page(client, sample_game):
    """GET /games/{id} returns game detail HTML page."""
    from src.schemas.game import GameDetailResponse

    mock_game = GameDetailResponse(**sample_game)
    with patch(
        "src.services.game_service.get_game_detail", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = mock_game
        response = await client.get("/games/1")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_game_detail_not_found(client):
    """GET /games/999 returns 404 when game does not exist."""
    with patch(
        "src.services.game_service.get_game_detail", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = None
        response = await client.get("/games/999")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_team_profile_page(client, sample_team):
    """GET /teams/{id} returns team profile HTML page."""
    from src.schemas.team import TeamWithTrend

    mock_team = TeamWithTrend(
        **sample_team,
        wins_last_10=7,
        losses_last_10=3,
        streak_type="W",
        streak_count=4,
        run_diff_last_10=18,
    )
    with patch(
        "src.services.team_service.get_team_detail", new_callable=AsyncMock
    ) as mock_svc, patch(
        "src.services.player_service.get_players_by_team", new_callable=AsyncMock
    ) as mock_roster:
        mock_svc.return_value = mock_team
        mock_roster.return_value = []
        response = await client.get("/teams/119")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_team_profile_not_found(client):
    """GET /teams/0 returns 404 when team does not exist."""
    with patch(
        "src.services.team_service.get_team_detail", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = None
        response = await client.get("/teams/0")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_pitch_arsenal_page(client):
    """GET /analytics/pitch-arsenal returns the search page."""
    response = await client.get("/analytics/pitch-arsenal")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_matchups_page(client):
    """GET /analytics/matchups returns the matchups page."""
    response = await client.get("/analytics/matchups")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_player_compare_page(client):
    """GET /players/compare returns the comparison page."""
    response = await client.get("/players/compare")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_standings_page(client):
    """GET /standings returns the standings page."""
    with patch(
        "src.services.analytics_service.get_standings", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = {}
        response = await client.get("/standings")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_prediction_accuracy_page(client):
    """GET /analytics/accuracy returns the accuracy page."""
    with patch(
        "src.services.analytics_service.get_prediction_accuracy", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = {"total": 0, "correct": 0, "accuracy": 0, "brier_score": 0, "calibration": [], "recent": []}
        response = await client.get("/analytics/accuracy")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_schedule_page(client):
    """GET /schedule returns the schedule page."""
    with patch(
        "src.services.game_service.get_weekly_schedule", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = {"start_date": date(2024, 7, 15), "end_date": date(2024, 7, 21), "dates": []}
        response = await client.get("/schedule")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
