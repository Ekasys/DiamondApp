"""Regression alerts API endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.dependencies import get_db
from src.schemas.alerts import AlertsSummaryResponse
from src.services import alerts_service

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("/regression", response_model=AlertsSummaryResponse)
async def regression_alerts(
    season_year: int = Query(default=2024, ge=2015, le=2030),
    min_batter_pa: int = Query(default=100, ge=1),
    min_pitcher_ip: float = Query(default=30.0, ge=1.0),
    severity: str | None = Query(default=None, pattern="^(low|medium|high|critical)$"),
    category: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Get all regression alerts for a season, optionally filtered."""
    return await alerts_service.get_alerts(
        db, season_year, min_batter_pa, min_pitcher_ip, severity, category
    )


@router.get("/regression/player/{player_id}", response_model=AlertsSummaryResponse)
async def player_alerts(
    player_id: int,
    season_year: int = Query(default=2024, ge=2015, le=2030),
    db: AsyncSession = Depends(get_db),
):
    """Get regression alerts for a specific player."""
    return await alerts_service.get_player_alerts(db, player_id, season_year)
