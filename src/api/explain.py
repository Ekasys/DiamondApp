"""Prediction explainability API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.dependencies import get_db
from src.schemas.explainability import PredictionExplanationResponse
from src.services import explain_service

router = APIRouter(prefix="/api/explain", tags=["explainability"])


@router.get("/game/{game_id}", response_model=PredictionExplanationResponse)
async def explain_game_prediction(
    game_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Get SHAP-based explanation for a game prediction."""
    result = await explain_service.explain_game(db, game_id)
    if not result:
        raise HTTPException(
            status_code=404,
            detail="No prediction or model available for this game",
        )
    return result
