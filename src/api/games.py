from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.dependencies import get_db
from src.schemas.game import GameDetailResponse
from src.services import game_service

router = APIRouter(prefix="/api/games", tags=["games"])


@router.get("", response_model=list[GameDetailResponse])
async def list_games(
    game_date: date | None = None,
    db: AsyncSession = Depends(get_db),
):
    """List games for a date. Defaults to today."""
    if game_date is None:
        game_date = date.today()
    return await game_service.get_games_for_date(db, game_date)


@router.get("/{game_id}", response_model=GameDetailResponse)
async def get_game(game_id: int, db: AsyncSession = Depends(get_db)):
    """Get a single game by ID."""
    game = await game_service.get_game_detail(db, game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    return game
