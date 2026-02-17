"""Shared test fixtures for SportsApp."""

from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from src.main import app
from src.dependencies import get_db


class FakeAsyncSession:
    """Mock async database session for testing without a real DB."""

    def __init__(self):
        self.execute = AsyncMock()
        self.commit = AsyncMock()
        self.rollback = AsyncMock()
        self.close = AsyncMock()
        self.flush = AsyncMock()
        self.refresh = AsyncMock()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


@pytest.fixture
def fake_db():
    """Provide a mock async session."""
    return FakeAsyncSession()


@pytest.fixture
async def client(fake_db):
    """FastAPI test client with mocked DB dependency."""
    async def override_get_db():
        yield fake_db

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest.fixture
def sample_game():
    """Sample game data for testing."""
    return {
        "id": 1,
        "mlb_game_pk": 745123,
        "season_year": 2024,
        "game_date": date(2024, 7, 15),
        "game_type": "R",
        "status": "final",
        "venue_name": "Dodger Stadium",
        "home_score": 5,
        "away_score": 3,
        "home_team_id": 119,
        "away_team_id": 137,
        "home_starter_id": 477132,
        "away_starter_id": 592789,
        "home_win_probability_pre": 0.58,
        "home_team_name": "Los Angeles Dodgers",
        "away_team_name": "San Francisco Giants",
        "home_team_abbrev": "LAD",
        "away_team_abbrev": "SF",
        "home_team_mlb_id": 119,
        "away_team_mlb_id": 137,
        "home_starter_name": "Clayton Kershaw",
        "away_starter_name": "Logan Webb",
    }


@pytest.fixture
def sample_team():
    """Sample team data for testing."""
    return {
        "id": 119,
        "mlb_id": 119,
        "name": "Los Angeles Dodgers",
        "abbreviation": "LAD",
        "league": "NL",
        "division": "NL West",
        "ballpark_name": "Dodger Stadium",
        "is_active": True,
    }


@pytest.fixture
def sample_team_with_trend(sample_team):
    """Sample team with trend data."""
    return {
        **sample_team,
        "wins_last_10": 7,
        "losses_last_10": 3,
        "streak_type": "W",
        "streak_count": 4,
        "run_diff_last_10": 18,
    }


@pytest.fixture
def sample_player():
    """Sample player data for testing."""
    return {
        "id": 660271,
        "mlb_id": 660271,
        "full_name": "Shohei Ohtani",
        "position": "DH",
        "bats": "L",
        "throws": "R",
        "birth_date": date(1994, 7, 5),
        "team_id": 119,
        "is_active": True,
        "batting_stats": [],
        "pitching_stats": [],
    }


@pytest.fixture
def sample_regression_candidates():
    """Sample regression candidates response."""
    return {
        "season_year": 2024,
        "threshold": 0.030,
        "overperformers": [
            {
                "player_id": 1,
                "full_name": "Lucky Larry",
                "pa": 250,
                "avg": 0.310,
                "xba": 0.270,
                "woba": 0.380,
                "xwoba": 0.340,
                "delta": 0.040,
            }
        ],
        "underperformers": [
            {
                "player_id": 2,
                "full_name": "Unlucky Pete",
                "pa": 300,
                "avg": 0.230,
                "xba": 0.270,
                "woba": 0.290,
                "xwoba": 0.340,
                "delta": -0.050,
            }
        ],
    }


@pytest.fixture
def sample_pitch_arsenal():
    """Sample pitch arsenal response."""
    return {
        "player_id": 477132,
        "season_year": 2024,
        "pitches": [
            {
                "pitch_type": "FF",
                "pitch_type_name": "4-Seam Fastball",
                "pitch_count": 500,
                "usage_pct": 45.0,
                "avg_velocity": 93.2,
                "max_velocity": 96.1,
                "avg_spin_rate": 2350,
                "avg_pfx_x": -5.2,
                "avg_pfx_z": 14.8,
                "whiff_pct": 22.5,
                "xwoba_against": 0.330,
            },
            {
                "pitch_type": "SL",
                "pitch_type_name": "Slider",
                "pitch_count": 300,
                "usage_pct": 27.0,
                "avg_velocity": 87.5,
                "max_velocity": 89.3,
                "avg_spin_rate": 2650,
                "avg_pfx_x": 2.8,
                "avg_pfx_z": 0.5,
                "whiff_pct": 35.2,
                "xwoba_against": 0.250,
            },
        ],
    }


@pytest.fixture
def sample_team_trends():
    """Sample team trends response."""
    return [
        {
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
    ]


@pytest.fixture
def sample_alerts_summary():
    """Sample alerts summary response matching AlertsSummaryResponse schema."""
    return {
        "season_year": 2024,
        "total_alerts": 2,
        "critical_count": 0,
        "high_count": 1,
        "medium_count": 1,
        "low_count": 0,
        "alerts": [
            {
                "player_id": 1,
                "player_name": "Lucky Larry",
                "position": "OF",
                "team_name": "Los Angeles Dodgers",
                "category": "batting_woba",
                "severity": "high",
                "direction": "overperforming",
                "actual_value": 0.380,
                "expected_value": 0.330,
                "delta": 0.050,
                "pa_or_ip": 250,
                "message": "wOBA .050 above expected - high regression risk",
                "generated_at": "2024-07-15T12:00:00+00:00",
            },
            {
                "player_id": 2,
                "player_name": "Unlucky Pete",
                "position": "1B",
                "team_name": "San Francisco Giants",
                "category": "batting_avg",
                "severity": "medium",
                "direction": "underperforming",
                "actual_value": 0.230,
                "expected_value": 0.270,
                "delta": -0.040,
                "pa_or_ip": 300,
                "message": "AVG .040 below expected - positive regression likely",
                "generated_at": "2024-07-15T12:00:00+00:00",
            },
        ],
    }
