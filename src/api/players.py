from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.dependencies import get_db
from src.schemas.player import PlayerDetailResponse, PlayerResponse
from src.services import player_service

router = APIRouter(prefix="/api/players", tags=["players"])


@router.get("/search", response_model=list[PlayerResponse])
async def search_players(
    q: str,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
):
    """Search players by name."""
    return await player_service.search_players(db, q, limit)


@router.get("/{player_id}", response_model=PlayerDetailResponse)
async def get_player(player_id: int, db: AsyncSession = Depends(get_db)):
    """Get player details with stats."""
    player = await player_service.get_player_detail(db, player_id)
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    return player
