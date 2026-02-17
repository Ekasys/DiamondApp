"""Train player stat projection models.

Usage:
    python -m scripts.train_player_models [--target-year 2025]

Builds Marcel-style weighted features from prior seasons,
trains per-stat models (Ridge, XGBoost Poisson), and saves artifacts.

Training approach: uses year N-1, N-2, N-3 features to predict year N actuals.
Walk-forward: trains on multiple target years to get more training data.
"""

import argparse
import json
import logging
import sys
from datetime import date

import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description="Train player projection models")
    parser.add_argument("--target-year", type=int, default=2025)
    args = parser.parse_args()

    from src.db.engine import SyncSessionLocal
    from src.db.models.stats import BattingStatsSeason, PitchingStatsSeason
    from src.ml.features.player_features import PlayerFeatureBuilder
    from src.ml.models.player_projection import PlayerProjectionModel

    target_year = args.target_year
    # Train on all available years from 2019+ (need N-1 season for features)
    # This uses the full backfill range instead of just 2 years
    train_years = list(range(2019, target_year + 1))

    with SyncSessionLocal() as session:
        builder = PlayerFeatureBuilder(session)

        # === BATTERS ===
        all_batter_features = []
        all_batter_targets = []

        for ty in train_years:
            logger.info("Building batter features for target year %d", ty)
            features_df = builder.build_batter_projection_features(ty, min_pa=100)
            if features_df.empty:
                logger.warning("No batter features for %d", ty)
                continue

            # Get actual stats for the target year
            target_stats = []
            for _, row in features_df.iterrows():
                actual = (
                    session.query(BattingStatsSeason)
                    .filter_by(player_id=row["player_id"], season_year=ty)
                    .first()
                )
                if actual and actual.pa and actual.pa >= 50:
                    target_stats.append({
                        "player_id": row["player_id"],
                        "avg": actual.avg,
                        "hr": actual.hr,
                        "rbi": actual.rbi,
                        "woba": actual.woba,
                        "war": actual.war,
                    })

            if target_stats:
                targets_df = pd.DataFrame(target_stats)
                # Align features with targets
                merged = features_df.merge(targets_df, on="player_id", how="inner")
                feat_cols = [c for c in features_df.columns if c != "player_id"]
                all_batter_features.append(merged[["player_id"] + feat_cols])
                all_batter_targets.append(merged[["player_id", "avg", "hr", "rbi", "woba", "war"]])

        # === PITCHERS ===
        all_pitcher_features = []
        all_pitcher_targets = []

        for ty in train_years:
            logger.info("Building pitcher features for target year %d", ty)
            features_df = builder.build_pitcher_projection_features(ty, min_ip=30)
            if features_df.empty:
                logger.warning("No pitcher features for %d", ty)
                continue

            target_stats = []
            for _, row in features_df.iterrows():
                actual = (
                    session.query(PitchingStatsSeason)
                    .filter_by(player_id=row["player_id"], season_year=ty)
                    .first()
                )
                if actual and actual.ip and actual.ip >= 20:
                    target_stats.append({
                        "player_id": row["player_id"],
                        "era": actual.era,
                        "woba_against": actual.xwoba_allowed,
                        "war": actual.war,
                    })

            if target_stats:
                targets_df = pd.DataFrame(target_stats)
                merged = features_df.merge(targets_df, on="player_id", how="inner")
                feat_cols = [c for c in features_df.columns if c != "player_id"]
                all_pitcher_features.append(merged[["player_id"] + feat_cols])
                all_pitcher_targets.append(
                    merged[["player_id", "era", "woba_against", "war"]]
                )

    # Combine all years
    model = PlayerProjectionModel()
    all_metrics = {}

    if all_batter_features:
        batter_feat = pd.concat(all_batter_features, ignore_index=True)
        batter_tgt = pd.concat(all_batter_targets, ignore_index=True)
        logger.info("Training batter models on %d samples", len(batter_feat))
        batter_metrics = model.train_batter_models(batter_feat, batter_tgt)
        all_metrics["batter"] = batter_metrics
    else:
        logger.warning("No batter training data available")

    if all_pitcher_features:
        pitcher_feat = pd.concat(all_pitcher_features, ignore_index=True)
        pitcher_tgt = pd.concat(all_pitcher_targets, ignore_index=True)
        logger.info("Training pitcher models on %d samples", len(pitcher_feat))
        pitcher_metrics = model.train_pitcher_models(pitcher_feat, pitcher_tgt)
        all_metrics["pitcher"] = pitcher_metrics
    else:
        logger.warning("No pitcher training data available")

    if not all_batter_features and not all_pitcher_features:
        logger.error("No training data found. Run backfill first.")
        sys.exit(1)

    path = model.save()
    logger.info("Model saved to: %s", path)

    logger.info("=== Training Results ===")
    logger.info(json.dumps(all_metrics, indent=2))


if __name__ == "__main__":
    main()
