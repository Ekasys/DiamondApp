"""Matchup analysis API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.dependencies import get_db
from src.schemas.matchups import MatchupStatsResponse, PitcherMatchupSummaryResponse
from src.services import matchup_service

router = APIRouter(prefix="/api/matchups", tags=["matchups"])


@router.get("/head-to-head", response_model=MatchupStatsResponse)
async def head_to_head(
    pitcher_id: int = Query(...),
    batter_id: int = Query(...),
    season_year: int = Query(default=2024, ge=2015, le=2030),
    db: AsyncSession = Depends(get_db),
):
    """Get Bayesian-stabilized matchup stats for a pitcher vs batter."""
    result = await matchup_service.get_matchup(db, pitcher_id, batter_id, season_year)
    if not result:
        raise HTTPException(status_code=404, detail="Matchup not found")
    return result


@router.get("/pitcher-summary/{pitcher_id}", response_model=PitcherMatchupSummaryResponse)
async def pitcher_matchup_summary(
    pitcher_id: int,
    season_year: int = Query(default=2024, ge=2015, le=2030),
    min_pa: int = Query(default=5, ge=1),
    db: AsyncSession = Depends(get_db),
):
    """Get all matchup results for a pitcher, classified by favorability."""
    result = await matchup_service.get_pitcher_summary(
        db, pitcher_id, season_year, min_pa
    )
    if not result:
        raise HTTPException(status_code=404, detail="No matchup data found")
    return result
