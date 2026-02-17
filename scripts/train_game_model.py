"""Train the game outcome prediction model.

Usage:
    python -m scripts.train_game_model [--start-year 2018] [--end-year 2026]

Builds features from historical games, trains the v4.0 GPU stacking
ensemble (3x XGBoost + LightGBM + meta-learner), evaluates on a
temporal holdout, and saves the model artifact.
"""

import argparse
import json
import logging
import sys
from datetime import date

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description="Train game outcome model")
    parser.add_argument("--start-year", type=int, default=2018)
    parser.add_argument("--end-year", type=int, default=date.today().year)
    args = parser.parse_args()

    from src.db.engine import SyncSessionLocal
    from src.ml.features.game_features import GameFeatureBuilder
    from src.ml.models.game_outcome import MODEL_VERSION, GameOutcomeModel

    start_date = date(args.start_year, 3, 20)
    end_date = date(args.end_year, 11, 5)

    logger.info("Building training dataset: %s to %s", start_date, end_date)

    with SyncSessionLocal() as session:
        builder = GameFeatureBuilder(session)
        df = builder.build_training_dataset(start_date, end_date)

    if df.empty:
        logger.error("No training data found. Run backfill first.")
        sys.exit(1)

    logger.info("Training dataset: %d rows, %d features", len(df), len(df.columns))

    model = GameOutcomeModel()
    metrics = model.train(df)

    # ── Summary ──────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("=== Training Results (v%s stacking ensemble) ===", MODEL_VERSION)
    logger.info("=" * 60)
    logger.info("Base models:         %d", metrics.get("n_base_models", 0))
    logger.info("Train / Val:         %d / %d", metrics.get("train_size", 0), metrics.get("val_size", 0))
    logger.info("Features initial:    %d", metrics.get("feature_count_initial", 0))
    logger.info("Features selected:   %d (pruned %d)",
                metrics.get("feature_count", 0), metrics.get("features_pruned", 0))
    logger.info("Sharpen factor:      %.2f", metrics.get("sharpen_factor", 1.0))
    logger.info("-" * 40)
    logger.info("Raw Brier Score:     %.4f", metrics.get("raw_ensemble_brier", 0))
    logger.info("Sharpened Brier:     %.4f (improvement=%.4f)",
                metrics["ensemble_brier"], metrics.get("brier_improvement", 0))
    logger.info("Ensemble AUC-ROC:    %.4f", metrics["ensemble_auc"])
    logger.info("Ensemble Log Loss:   %.4f", metrics["ensemble_logloss"])
    logger.info("-" * 40)

    # Per-model breakdown
    for model_name in ["xgb_deep", "xgb_wide", "xgb_diverse", "lgbm"]:
        auc_key = f"{model_name}_auc"
        brier_key = f"{model_name}_brier"
        if auc_key in metrics:
            logger.info("  %-16s AUC=%.4f  Brier=%.4f",
                        model_name, metrics[auc_key], metrics.get(brier_key, 0))

    logger.info("-" * 40)
    logger.info("Home win rate:       train=%.4f, val=%.4f",
                metrics.get("home_win_rate_train", 0), metrics.get("home_win_rate_val", 0))
    logger.info("Prob distribution:   mean=%.4f, stddev=%.4f, IQR=%.4f, range=[%.3f, %.3f]",
                metrics.get("prob_mean", 0), metrics.get("prob_stddev", 0),
                metrics.get("prob_iqr", 0), metrics.get("prob_min", 0), metrics.get("prob_max", 0))
    logger.info("Validation range:    %s", metrics.get("val_date_range", "N/A"))
    logger.info("Total training time: %.1fs", metrics.get("training_time_seconds", 0))

    logger.info("")
    logger.info("Top 20 features:")
    for feat in metrics.get("top_features", []):
        logger.info("  %-35s %.4f", feat["name"], feat["importance"])

    path = model.save()
    logger.info("Model saved to: %s", path)

    # Save metrics
    metrics_path = path.replace(".joblib", "_metrics.json")
    serializable_metrics = {}
    for k, v in metrics.items():
        if isinstance(v, (int, float, str, list, dict, bool)):
            serializable_metrics[k] = v
        elif hasattr(v, "item"):
            serializable_metrics[k] = v.item()
    with open(metrics_path, "w") as f:
        json.dump(serializable_metrics, f, indent=2)
    logger.info("Metrics saved to: %s", metrics_path)


if __name__ == "__main__":
    main()
