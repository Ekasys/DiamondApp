from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.dependencies import get_db
from src.db.repositories import prediction_repo
from src.schemas.prediction import PlayerProjectionResponse, PredictionResponse

router = APIRouter(prefix="/api/predictions", tags=["predictions"])


@router.get("", response_model=list[PredictionResponse])
async def list_predictions(
    game_date: date | None = None,
    db: AsyncSession = Depends(get_db),
):
    """List predictions for a date. Defaults to today."""
    if game_date is None:
        game_date = date.today()
    predictions = await prediction_repo.get_predictions_by_date(db, game_date)
    return [PredictionResponse.model_validate(p) for p in predictions]


@router.get("/game/{game_id}", response_model=list[PredictionResponse])
async def get_game_predictions(game_id: int, db: AsyncSession = Depends(get_db)):
    """Get all predictions for a specific game."""
    predictions = await prediction_repo.get_predictions_for_game(db, game_id)
    return [PredictionResponse.model_validate(p) for p in predictions]


@router.get("/player/{player_id}", response_model=list[PlayerProjectionResponse])
async def get_player_projections(
    player_id: int,
    season_year: int | None = None,
    db: AsyncSession = Depends(get_db),
):
    """Get stat projections for a player."""
    projections = await prediction_repo.get_player_projections(db, player_id, season_year)
    return [PlayerProjectionResponse.model_validate(p) for p in projections]
