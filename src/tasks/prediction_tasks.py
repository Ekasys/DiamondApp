"""Celery tasks for ML prediction generation."""

import logging
import os
from datetime import date, datetime, timezone

from src.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    name="src.tasks.prediction_tasks.generate_daily_predictions",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=600,
    max_retries=3,
)
def generate_daily_predictions(self):
    """Generate win probability predictions for today's scheduled games.

    Loads the trained game outcome model, builds features for each
    scheduled game, and stores predictions in the database.
    """
    from src.config import settings
    from src.db.engine import SyncSessionLocal
    from src.db.models.game import Game
    from src.db.models.prediction import Prediction
    from src.ml.features.game_features import GameFeatureBuilder
    from src.ml.models.game_outcome import MODEL_NAME as GAME_MODEL_NAME
    from src.ml.models.game_outcome import MODEL_VERSION, GameOutcomeModel

    model_path = os.path.join(settings.model_artifacts_dir, f"{GAME_MODEL_NAME}.joblib")
    if not os.path.exists(model_path):
        logger.warning("Game outcome model not found at %s. Run training first.", model_path)
        return {"status": "model_not_found", "predictions_generated": 0}

    model = GameOutcomeModel()
    model.load()

    today = date.today()
    now = datetime.now(timezone.utc)

    with SyncSessionLocal() as session:
        # Get today's scheduled games
        games = (
            session.query(Game)
            .filter(
                Game.game_date == today,
                Game.status.in_(["scheduled", "pre_game"]),
            )
            .all()
        )

        if not games:
            logger.info("No scheduled games for %s", today)
            return {"status": "no_games", "predictions_generated": 0}

        builder = GameFeatureBuilder(session)
        count = 0

        for game in games:
            features = builder.build_features_for_game(game)
            if features is None:
                logger.warning("Could not build features for game %d", game.id)
                continue

            prob = model.predict_single(features)

            # Check for existing prediction today
            existing = (
                session.query(Prediction)
                .filter_by(game_id=game.id, model_name=GAME_MODEL_NAME)
                .first()
            )

            if existing:
                existing.home_win_probability = prob
                existing.feature_snapshot = features
                existing.predicted_at = now
                existing.model_version = MODEL_VERSION
            else:
                prediction = Prediction(
                    game_id=game.id,
                    model_name=GAME_MODEL_NAME,
                    model_version=MODEL_VERSION,
                    home_win_probability=round(prob, 4),
                    confidence_score=_confidence_from_prob(prob),
                    feature_snapshot=_sanitize_features(features),
                    predicted_at=now,
                )
                session.add(prediction)

            # Also update the game's pre-game probability
            game.home_win_probability_pre = round(prob, 4)
            count += 1

        session.commit()

    logger.info("Generated %d predictions for %s", count, today)
    return {"status": "success", "predictions_generated": count, "date": str(today)}


@celery_app.task(
    name="src.tasks.prediction_tasks.generate_weekly_projections",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=600,
    max_retries=3,
)
def generate_weekly_projections(self):
    """Generate player stat projections for the current season.

    Loads trained player projection models and generates projections
    for all qualifying active players.  Uses upsert logic so that
    re-running on the same day updates existing rows instead of
    creating duplicates.
    """
    from src.config import settings
    from src.db.engine import SyncSessionLocal
    from src.db.models.prediction import PlayerProjection
    from src.ml.features.player_features import PlayerFeatureBuilder
    from src.ml.models.player_projection import (
        MODEL_NAME as PROJ_MODEL_NAME,
        MODEL_VERSION,
        PlayerProjectionModel,
    )

    model_path = os.path.join(settings.model_artifacts_dir, f"{PROJ_MODEL_NAME}.joblib")
    if not os.path.exists(model_path):
        logger.warning("Player projection model not found at %s.", model_path)
        return {"status": "model_not_found", "projections_generated": 0}

    model = PlayerProjectionModel()
    model.load()

    current_year = date.today().year
    today = date.today()
    now = datetime.now(timezone.utc)

    with SyncSessionLocal() as session:
        builder = PlayerFeatureBuilder(session)
        count = 0

        # Batter projections
        if model.batter_models:
            batter_features = builder.build_batter_projection_features(
                current_year, min_pa=100
            )
            if not batter_features.empty:
                batter_preds = model.predict_batter(batter_features)
                for _, row in batter_preds.iterrows():
                    player_id = int(row["player_id"])

                    # Upsert: check for existing projection
                    existing = (
                        session.query(PlayerProjection)
                        .filter_by(
                            player_id=player_id,
                            season_year=current_year,
                            projection_date=today,
                            model_name=PROJ_MODEL_NAME,
                        )
                        .first()
                    )

                    if existing:
                        existing.model_version = MODEL_VERSION
                        existing.projected_avg = row.get("projected_avg")
                        existing.projected_hr = (
                            int(row["projected_hr"]) if "projected_hr" in row else None
                        )
                        existing.projected_rbi = (
                            int(row["projected_rbi"]) if "projected_rbi" in row else None
                        )
                        existing.projected_woba = row.get("projected_woba")
                        existing.projected_war = row.get("projected_war")
                        existing.predicted_at = now
                    else:
                        proj = PlayerProjection(
                            player_id=player_id,
                            season_year=current_year,
                            projection_date=today,
                            model_name=PROJ_MODEL_NAME,
                            model_version=MODEL_VERSION,
                            projected_avg=row.get("projected_avg"),
                            projected_hr=(
                                int(row["projected_hr"]) if "projected_hr" in row else None
                            ),
                            projected_rbi=(
                                int(row["projected_rbi"]) if "projected_rbi" in row else None
                            ),
                            projected_woba=row.get("projected_woba"),
                            projected_war=row.get("projected_war"),
                            predicted_at=now,
                        )
                        session.add(proj)

                    count += 1

        # Pitcher projections
        if model.pitcher_models:
            pitcher_features = builder.build_pitcher_projection_features(
                current_year, min_ip=30
            )
            if not pitcher_features.empty:
                pitcher_preds = model.predict_pitcher(pitcher_features)
                for _, row in pitcher_preds.iterrows():
                    player_id = int(row["player_id"])

                    # Upsert: check for existing projection
                    existing = (
                        session.query(PlayerProjection)
                        .filter_by(
                            player_id=player_id,
                            season_year=current_year,
                            projection_date=today,
                            model_name=PROJ_MODEL_NAME,
                        )
                        .first()
                    )

                    if existing:
                        existing.model_version = MODEL_VERSION
                        existing.projected_era = row.get("projected_era")
                        existing.projected_woba = row.get("projected_woba")
                        existing.projected_war = row.get("projected_war")
                        existing.predicted_at = now
                    else:
                        proj = PlayerProjection(
                            player_id=player_id,
                            season_year=current_year,
                            projection_date=today,
                            model_name=PROJ_MODEL_NAME,
                            model_version=MODEL_VERSION,
                            projected_era=row.get("projected_era"),
                            projected_woba=row.get("projected_woba"),
                            projected_war=row.get("projected_war"),
                            predicted_at=now,
                        )
                        session.add(proj)

                    count += 1

        session.commit()

    logger.info("Generated %d player projections for %d", count, current_year)
    return {"status": "success", "projections_generated": count}


@celery_app.task(
    name="src.tasks.prediction_tasks.backfill_prediction_outcomes",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=600,
    max_retries=3,
)
def backfill_prediction_outcomes(self):
    """Update past predictions with actual game outcomes.

    Runs daily to fill in actual_outcome for games that have completed.
    """
    from src.db.engine import SyncSessionLocal
    from src.db.models.game import Game
    from src.db.models.prediction import Prediction

    with SyncSessionLocal() as session:
        # Find predictions without outcomes where the game is final
        predictions = (
            session.query(Prediction)
            .join(Game, Game.id == Prediction.game_id)
            .filter(
                Prediction.actual_outcome.is_(None),
                Game.status == "final",
                Game.home_score.isnot(None),
                Game.away_score.isnot(None),
            )
            .all()
        )

        count = 0
        for pred in predictions:
            game = session.get(Game, pred.game_id)
            if game and game.home_score is not None and game.away_score is not None:
                pred.actual_outcome = (
                    "home_win" if game.home_score > game.away_score else "away_win"
                )
                count += 1

        session.commit()

    logger.info("Backfilled %d prediction outcomes", count)
    return {"outcomes_filled": count}


def _confidence_from_prob(prob: float) -> float:
    """Convert probability to a confidence score.

    Confidence is higher when the model is more decisive
    (probability far from 0.5).
    """
    return round(abs(prob - 0.5) * 2, 4)


def _sanitize_features(features: dict) -> dict:
    """Convert feature values to JSON-safe types."""
    sanitized = {}
    for k, v in features.items():
        if isinstance(v, (int, float, str, bool)):
            sanitized[k] = v
        elif hasattr(v, "item"):  # numpy scalar
            sanitized[k] = v.item()
        else:
            sanitized[k] = str(v)
    return sanitized
