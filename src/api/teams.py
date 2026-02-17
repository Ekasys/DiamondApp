from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.dependencies import get_db
from src.schemas.team import TeamResponse, TeamWithTrend
from src.services import team_service

router = APIRouter(prefix="/api/teams", tags=["teams"])


@router.get("", response_model=list[TeamResponse])
async def list_teams(db: AsyncSession = Depends(get_db)):
    """List all active MLB teams."""
    return await team_service.get_all_teams(db)


@router.get("/{team_id}", response_model=TeamWithTrend)
async def get_team(team_id: int, db: AsyncSession = Depends(get_db)):
    """Get team details with trend data."""
    team = await team_service.get_team_detail(db, team_id)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    return team
