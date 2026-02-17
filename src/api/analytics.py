"""Analytics API endpoints.

Provides access to expected stats, pitch arsenal, team trends,
and win probability data.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.dependencies import get_db
from src.schemas.analytics import (
    ArsenalLeaderEntry,
    PitchArsenalResponse,
    RegressionCandidatesResponse,
    TeamTrendResponse,
    WPAGameResponse,
    WPALeadersResponse,
)
from src.services import analytics_service

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/expected-stats/regression-candidates", response_model=RegressionCandidatesResponse)
async def regression_candidates(
    season_year: int = Query(default=2024, ge=2015, le=2030),
    threshold: float = Query(default=0.030, ge=0.01, le=0.1),
    min_pa: int = Query(default=100, ge=1),
    db: AsyncSession = Depends(get_db),
):
    """Get batters whose actual stats diverge significantly from expected."""
    return await analytics_service.get_regression_candidates(
        db, season_year, threshold, min_pa
    )


@router.get("/pitch-arsenal/{player_id}", response_model=PitchArsenalResponse)
async def pitch_arsenal(
    player_id: int,
    season_year: int = Query(default=2024, ge=2015, le=2030),
    db: AsyncSession = Depends(get_db),
):
    """Get pitch arsenal breakdown for a pitcher."""
    result = await analytics_service.get_pitch_arsenal(db, player_id, season_year)
    if not result:
        raise HTTPException(status_code=404, detail="No pitch data found")
    return result


@router.get("/pitch-arsenal-leaderboard/{pitch_type}", response_model=list[ArsenalLeaderEntry])
async def pitch_arsenal_leaderboard(
    pitch_type: str,
    season_year: int = Query(default=2024, ge=2015, le=2030),
    sort_by: str = Query(default="whiff_pct", pattern="^(whiff_pct|xwoba_against|avg_velocity)$"),
    min_pitches: int = Query(default=100, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Get leaderboard for a specific pitch type across all pitchers."""
    return await analytics_service.get_arsenal_leaderboard(
        db, season_year, pitch_type, sort_by, min_pitches, limit
    )


@router.get("/team-trends", response_model=list[TeamTrendResponse])
async def team_trends(
    as_of_date: date | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Get trend data for all teams."""
    target_date = as_of_date or date.today()
    return await analytics_service.get_all_team_trends(db, target_date)


@router.get("/team-trends/{team_id}", response_model=TeamTrendResponse)
async def team_trend(
    team_id: int,
    as_of_date: date | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Get trend data for a specific team."""
    target_date = as_of_date or date.today()
    result = await analytics_service.get_team_trend(db, team_id, target_date)
    if not result:
        raise HTTPException(status_code=404, detail="Team not found")
    return result


@router.get("/wpa/game/{game_id}", response_model=WPAGameResponse)
async def game_wpa(
    game_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get per-play WPA for a game."""
    return await analytics_service.get_game_wpa(db, game_id)


@router.get("/wpa/game/{game_id}/leaders", response_model=WPALeadersResponse)
async def game_wpa_leaders(
    game_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get WPA leaders (positive and negative) for a game."""
    return await analytics_service.get_game_wpa_leaders(db, game_id)
