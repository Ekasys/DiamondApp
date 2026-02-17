"""Backfill predictions for historical games using the trained model.

Usage:
    python -m scripts.backfill_predictions [--start-year 2024] [--end-year 2025]

Loads the trained game outcome model, generates predictions for all
completed games in the date range, and stores them with actual outcomes
already filled in. This populates the Prediction Accuracy Tracker.

Uses GPU batch inference when available for maximum throughput.
"""

import argparse
import logging
import time
from datetime import date, datetime, timezone

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description="Backfill historical predictions")
    parser.add_argument("--start-year", type=int, default=2023)
    parser.add_argument("--end-year", type=int, default=date.today().year)
    args = parser.parse_args()

    import os

    import numpy as np
    import pandas as pd

    from src.config import settings
    from src.db.engine import SyncSessionLocal
    from src.db.models.game import Game
    from src.db.models.prediction import Prediction
    from src.ml.features.game_features import GameFeatureBuilder
    from src.ml.models.game_outcome import MODEL_NAME, MODEL_VERSION, GameOutcomeModel

    model_path = os.path.join(settings.model_artifacts_dir, f"{MODEL_NAME}.joblib")
    if not os.path.exists(model_path):
        logger.error("Model not found at %s. Train the model first.", model_path)
        return

    # Load model — keep on GPU if available for batch inference
    model = GameOutcomeModel()
    model.load()

    # Check if CUDA is available and move base models back to GPU for batch work
    try:
        import xgboost
        build_info = xgboost.build_info()
        if build_info.get("USE_CUDA"):
            gpu_count = 0
            for name, bm in model.base_models.items():
                try:
                    if hasattr(bm, "set_params"):
                        bm.set_params(device="cuda")
                        gpu_count += 1
                except Exception:
                    pass
            logger.info("Moved %d/%d base models to GPU (CUDA) for batch inference",
                        gpu_count, len(model.base_models))
        else:
            logger.info("Using CPU for inference (no CUDA)")
    except Exception:
        logger.info("Using CPU for inference")

    start_date = date(args.start_year, 3, 20)
    end_date = date(args.end_year, 11, 5)
    if args.end_year == date.today().year:
        end_date = min(end_date, date.today())

    now = datetime.now(timezone.utc)

    with SyncSessionLocal() as session:
        # Get all completed games
        games = (
            session.query(Game)
            .filter(
                Game.status == "final",
                Game.game_date >= start_date,
                Game.game_date <= end_date,
                Game.home_score.isnot(None),
                Game.away_score.isnot(None),
            )
            .order_by(Game.game_date)
            .all()
        )

        # Filter out games that already have predictions
        existing_game_ids = set(
            r[0] for r in session.query(Prediction.game_id)
            .filter(Prediction.model_name == MODEL_NAME)
            .all()
        )
        games_to_predict = [g for g in games if g.id not in existing_game_ids]
        skipped = len(games) - len(games_to_predict)

        logger.info(
            "Generating predictions for %d games (%d skipped, %s to %s)",
            len(games_to_predict), skipped, start_date, end_date,
        )

        if not games_to_predict:
            logger.info("No new games to predict.")
            return

        # ── Phase 1: Build features for all games ─────────────────────
        t0 = time.perf_counter()
        builder = GameFeatureBuilder(session)

        feature_rows = []
        game_refs = []  # parallel list of Game objects
        build_errors = 0

        for i, game in enumerate(games_to_predict):
            try:
                features = builder.build_features_for_game(game)
                if features is None:
                    build_errors += 1
                    continue
                feature_rows.append(features)
                game_refs.append(game)
            except Exception as e:
                build_errors += 1
                if build_errors <= 5:
                    logger.warning("Feature build error on game %d: %s", game.id, e)

            if (i + 1) % 2000 == 0:
                logger.info("  … built features for %d / %d games", i + 1, len(games_to_predict))

        t_features = time.perf_counter() - t0
        logger.info(
            "Features built for %d games in %.1fs (%.0f games/sec)",
            len(feature_rows), t_features, len(feature_rows) / max(t_features, 0.01),
        )

        if not feature_rows:
            logger.info("No features could be built.")
            return

        # ── Phase 2: Batch GPU inference ──────────────────────────────
        t1 = time.perf_counter()
        df = pd.DataFrame(feature_rows)
        probs = model.predict(df)
        t_predict = time.perf_counter() - t1
        logger.info(
            "Batch inference: %d predictions in %.3fs (%.0f predictions/sec)",
            len(probs), t_predict, len(probs) / max(t_predict, 0.001),
        )

        # ── Phase 3: Store predictions ────────────────────────────────
        t2 = time.perf_counter()
        total = 0
        for game, prob, features in zip(game_refs, probs, feature_rows):
            actual = "home_win" if game.home_score > game.away_score else "away_win"
            confidence = round(abs(float(prob) - 0.5) * 2, 4)

            # Sanitize features for JSON
            sanitized = {}
            for k, v in features.items():
                if isinstance(v, (int, float, str, bool)):
                    sanitized[k] = v
                elif hasattr(v, "item"):
                    sanitized[k] = v.item()
                else:
                    sanitized[k] = str(v)

            prediction = Prediction(
                game_id=game.id,
                model_name=MODEL_NAME,
                model_version=MODEL_VERSION,
                home_win_probability=round(float(prob), 4),
                confidence_score=confidence,
                feature_snapshot=sanitized,
                predicted_at=now,
                actual_outcome=actual,
            )
            session.add(prediction)
            total += 1

            if total % 1000 == 0:
                session.flush()

        session.commit()
        t_store = time.perf_counter() - t2

    t_total = time.perf_counter() - t0
    logger.info("=" * 60)
    logger.info(
        "Done: %d predictions generated, %d skipped, %d errors",
        total, skipped + build_errors, build_errors,
    )
    logger.info(
        "Timing: features=%.1fs, inference=%.3fs, store=%.1fs, total=%.1fs",
        t_features, t_predict, t_store, t_total,
    )


if __name__ == "__main__":
    main()
