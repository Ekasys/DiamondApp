"""Tests for /api/games endpoints."""

import pytest
from unittest.mock import patch, AsyncMock

from src.schemas.game import GameDetailResponse


@pytest.mark.asyncio
async def test_list_games_default_date(client, sample_game):
    """GET /api/games returns today's games when no date specified."""
    mock_response = GameDetailResponse(**sample_game)
    with patch(
        "src.services.game_service.get_games_for_date", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = [mock_response]
        response = await client.get("/api/games")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["home_team_name"] == "Los Angeles Dodgers"


@pytest.mark.asyncio
async def test_list_games_specific_date(client, sample_game):
    """GET /api/games?game_date=2024-07-15 filters by date."""
    mock_response = GameDetailResponse(**sample_game)
    with patch(
        "src.services.game_service.get_games_for_date", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = [mock_response]
        response = await client.get("/api/games?game_date=2024-07-15")
    assert response.status_code == 200
    mock_svc.assert_called_once()


@pytest.mark.asyncio
async def test_list_games_empty(client):
    """GET /api/games returns empty list when no games found."""
    with patch(
        "src.services.game_service.get_games_for_date", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = []
        response = await client.get("/api/games")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_get_game_by_id(client, sample_game):
    """GET /api/games/1 returns game detail."""
    mock_response = GameDetailResponse(**sample_game)
    with patch(
        "src.services.game_service.get_game_detail", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = mock_response
        response = await client.get("/api/games/1")
    assert response.status_code == 200
    data = response.json()
    assert data["venue_name"] == "Dodger Stadium"
    assert data["home_team_name"] == "Los Angeles Dodgers"
    assert data["away_team_name"] == "San Francisco Giants"


@pytest.mark.asyncio
async def test_get_game_not_found(client):
    """GET /api/games/999 returns 404 when game does not exist."""
    with patch(
        "src.services.game_service.get_game_detail", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = None
        response = await client.get("/api/games/999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Game not found"


@pytest.mark.asyncio
async def test_list_games_response_structure(client, sample_game):
    """GET /api/games response includes expected fields."""
    mock_response = GameDetailResponse(**sample_game)
    with patch(
        "src.services.game_service.get_games_for_date", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = [mock_response]
        response = await client.get("/api/games")
    data = response.json()
    game = data[0]
    expected_fields = [
        "id", "mlb_game_pk", "season_year", "game_date",
        "game_type", "status", "venue_name", "home_score",
        "away_score", "home_team_id", "away_team_id",
    ]
    for field in expected_fields:
        assert field in game, f"Missing field: {field}"
