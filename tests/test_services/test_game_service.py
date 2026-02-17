"""Tests for game service layer."""

import pytest
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

from src.services.game_service import get_games_for_date, get_game_detail


def _make_mock_game(**overrides):
    """Create a mock Game ORM object with relationships."""
    game = MagicMock()
    game.id = overrides.get("id", 1)
    game.mlb_game_pk = overrides.get("mlb_game_pk", 745123)
    game.season_year = overrides.get("season_year", 2024)
    game.game_date = overrides.get("game_date", date(2024, 7, 15))
    game.game_type = overrides.get("game_type", "R")
    game.status = overrides.get("status", "final")
    game.venue_name = overrides.get("venue_name", "Dodger Stadium")
    game.home_score = overrides.get("home_score", 5)
    game.away_score = overrides.get("away_score", 3)
    game.home_team_id = overrides.get("home_team_id", 119)
    game.away_team_id = overrides.get("away_team_id", 137)
    game.home_starter_id = overrides.get("home_starter_id", 477132)
    game.away_starter_id = overrides.get("away_starter_id", 592789)
    game.home_win_probability_pre = overrides.get("home_win_probability_pre", 0.58)

    # Related objects
    game.home_team = MagicMock()
    game.home_team.name = "Los Angeles Dodgers"
    game.home_team.abbreviation = "LAD"
    game.home_team.mlb_id = 119
    game.away_team = MagicMock()
    game.away_team.name = "San Francisco Giants"
    game.away_team.abbreviation = "SF"
    game.away_team.mlb_id = 137
    game.home_starter = MagicMock()
    game.home_starter.full_name = "Clayton Kershaw"
    game.away_starter = MagicMock()
    game.away_starter.full_name = "Logan Webb"
    return game


@pytest.mark.asyncio
async def test_get_games_for_date_returns_list(fake_db):
    """get_games_for_date returns a list of GameDetailResponse."""
    mock_game = _make_mock_game()
    with patch(
        "src.services.game_service.game_repo.get_games_by_date",
        new_callable=AsyncMock,
    ) as mock_repo:
        mock_repo.return_value = [mock_game]
        result = await get_games_for_date(fake_db, date(2024, 7, 15))
    assert len(result) == 1
    assert result[0].home_team_name == "Los Angeles Dodgers"
    assert result[0].away_team_name == "San Francisco Giants"


@pytest.mark.asyncio
async def test_get_games_for_date_empty(fake_db):
    """get_games_for_date returns empty list when no games found."""
    with patch(
        "src.services.game_service.game_repo.get_games_by_date",
        new_callable=AsyncMock,
    ) as mock_repo:
        mock_repo.return_value = []
        result = await get_games_for_date(fake_db, date(2024, 1, 1))
    assert result == []


@pytest.mark.asyncio
async def test_get_games_for_date_multiple_games(fake_db):
    """get_games_for_date returns multiple games when available."""
    game1 = _make_mock_game(id=1)
    game2 = _make_mock_game(id=2, venue_name="Oracle Park")
    with patch(
        "src.services.game_service.game_repo.get_games_by_date",
        new_callable=AsyncMock,
    ) as mock_repo:
        mock_repo.return_value = [game1, game2]
        result = await get_games_for_date(fake_db, date(2024, 7, 15))
    assert len(result) == 2


@pytest.mark.asyncio
async def test_get_game_detail_found(fake_db):
    """get_game_detail returns GameDetailResponse when game found."""
    mock_game = _make_mock_game()
    with patch(
        "src.services.game_service.game_repo.get_game_by_id",
        new_callable=AsyncMock,
    ) as mock_repo:
        mock_repo.return_value = mock_game
        result = await get_game_detail(fake_db, 1)
    assert result is not None
    assert result.venue_name == "Dodger Stadium"
    assert result.home_starter_name == "Clayton Kershaw"
    assert result.away_starter_name == "Logan Webb"


@pytest.mark.asyncio
async def test_get_game_detail_not_found(fake_db):
    """get_game_detail returns None when game is not found."""
    with patch(
        "src.services.game_service.game_repo.get_game_by_id",
        new_callable=AsyncMock,
    ) as mock_repo:
        mock_repo.return_value = None
        result = await get_game_detail(fake_db, 999)
    assert result is None


@pytest.mark.asyncio
async def test_get_game_detail_no_starters(fake_db):
    """get_game_detail handles games where starters are None."""
    mock_game = _make_mock_game()
    mock_game.home_starter = None
    mock_game.away_starter = None
    mock_game.home_starter_id = None
    mock_game.away_starter_id = None
    with patch(
        "src.services.game_service.game_repo.get_game_by_id",
        new_callable=AsyncMock,
    ) as mock_repo:
        mock_repo.return_value = mock_game
        result = await get_game_detail(fake_db, 1)
    assert result is not None
    assert result.home_starter_name is None
    assert result.away_starter_name is None
