"""Tests for /api/players endpoints."""

import pytest
from unittest.mock import patch, AsyncMock

from src.schemas.player import PlayerDetailResponse, PlayerResponse


@pytest.mark.asyncio
async def test_search_players(client, sample_player):
    """GET /api/players/search?q=Ohtani returns matching players."""
    # PlayerResponse does not include batting_stats/pitching_stats
    player_data = {
        k: v
        for k, v in sample_player.items()
        if k not in ("batting_stats", "pitching_stats")
    }
    mock_response = PlayerResponse(**player_data)
    with patch(
        "src.services.player_service.search_players", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = [mock_response]
        response = await client.get("/api/players/search?q=Ohtani")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["full_name"] == "Shohei Ohtani"


@pytest.mark.asyncio
async def test_search_players_empty(client):
    """GET /api/players/search?q=zzz returns empty list when no match."""
    with patch(
        "src.services.player_service.search_players", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = []
        response = await client.get("/api/players/search?q=zzz")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_get_player_by_id(client, sample_player):
    """GET /api/players/660271 returns player detail with stats."""
    mock_response = PlayerDetailResponse(**sample_player)
    with patch(
        "src.services.player_service.get_player_detail", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = mock_response
        response = await client.get("/api/players/660271")
    assert response.status_code == 200
    data = response.json()
    assert data["full_name"] == "Shohei Ohtani"
    assert data["position"] == "DH"
    assert data["bats"] == "L"
    assert data["throws"] == "R"


@pytest.mark.asyncio
async def test_get_player_not_found(client):
    """GET /api/players/0 returns 404 when player does not exist."""
    with patch(
        "src.services.player_service.get_player_detail", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = None
        response = await client.get("/api/players/0")
    assert response.status_code == 404
    assert response.json()["detail"] == "Player not found"


@pytest.mark.asyncio
async def test_get_player_response_includes_stats_arrays(client, sample_player):
    """GET /api/players/{id} response includes batting_stats and pitching_stats."""
    mock_response = PlayerDetailResponse(**sample_player)
    with patch(
        "src.services.player_service.get_player_detail", new_callable=AsyncMock
    ) as mock_svc:
        mock_svc.return_value = mock_response
        response = await client.get("/api/players/660271")
    data = response.json()
    assert "batting_stats" in data
    assert "pitching_stats" in data
    assert isinstance(data["batting_stats"], list)
    assert isinstance(data["pitching_stats"], list)
