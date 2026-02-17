from fastapi import APIRouter

from src.api.alerts import router as alerts_router
from src.api.analytics import router as analytics_router
from src.api.explain import router as explain_router
from src.api.games import router as games_router
from src.api.matchups import router as matchups_router
from src.api.players import router as players_router
from src.api.predictions import router as predictions_router
from src.api.teams import router as teams_router

api_router = APIRouter()
api_router.include_router(games_router)
api_router.include_router(players_router)
api_router.include_router(teams_router)
api_router.include_router(predictions_router)
api_router.include_router(analytics_router)
api_router.include_router(matchups_router)
api_router.include_router(alerts_router)
api_router.include_router(explain_router)
