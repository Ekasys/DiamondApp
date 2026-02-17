"""Prediction explainability service layer."""

import asyncio
import logging
from functools import partial

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models.game import Game
from src.db.models.prediction import Prediction
from src.services.cache import CacheTTL, cached

logger = logging.getLogger(__name__)


@cached("explain", ttl=CacheTTL.EXPLAINABILITY)
async def explain_game(
    db: AsyncSession,
    game_id: int,
) -> dict | None:
    """Explain a game's prediction using SHAP values.

    Loads the prediction's feature_snapshot and runs SHAP TreeExplainer
    on the XGBoost model component.
    """
    # Get prediction with feature snapshot
    stmt = (
        select(Prediction)
        .where(Prediction.game_id == game_id)
        .order_by(Prediction.predicted_at.desc())
        .limit(1)
    )
    result = await db.execute(stmt)
    prediction = result.scalar_one_or_none()

    if not prediction or not prediction.feature_snapshot:
        return None

    features = prediction.feature_snapshot

    # Run SHAP in executor (CPU-bound)
    loop = asyncio.get_event_loop()

    def _explain(feats, gid):
        try:
            from src.analytics.explainability import PredictionExplainer
            from src.ml.models.game_outcome import GameOutcomeModel

            model = GameOutcomeModel()
            model.load()

            explainer = PredictionExplainer(model)
            explanation = explainer.explain_prediction(feats, game_id=gid)

            return {
                "game_id": explanation.game_id,
                "home_win_prob": explanation.home_win_prob,
                "base_probability": explanation.base_probability,
                "top_home_factors": [
                    {
                        "feature_name": f.feature_name,
                        "display_name": f.display_name,
                        "feature_value": f.feature_value,
                        "shap_value": f.shap_value,
                        "direction": f.direction,
                        "magnitude": f.magnitude,
                    }
                    for f in explanation.top_home_factors
                ],
                "top_away_factors": [
                    {
                        "feature_name": f.feature_name,
                        "display_name": f.display_name,
                        "feature_value": f.feature_value,
                        "shap_value": f.shap_value,
                        "direction": f.direction,
                        "magnitude": f.magnitude,
                    }
                    for f in explanation.top_away_factors
                ],
                "all_factors": [
                    {
                        "feature_name": f.feature_name,
                        "display_name": f.display_name,
                        "feature_value": f.feature_value,
                        "shap_value": f.shap_value,
                        "direction": f.direction,
                        "magnitude": f.magnitude,
                    }
                    for f in explanation.all_factors
                ],
                "narrative": explanation.narrative,
            }
        except FileNotFoundError:
            logger.warning("Game outcome model not found, cannot explain prediction")
            return None
        except Exception as e:
            logger.error("SHAP explanation failed: %s", e)
            return None

    return await loop.run_in_executor(None, partial(_explain, features, game_id))
