"""Player stat projection models.

Separate models per stat type:
- Batting AVG: Ridge regression
- HR: Poisson regression via XGBoost (count data)
- wOBA: XGBoost regression
- ERA: Ridge regression
- Pitcher WAR: XGBoost regression
"""

import logging
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

from src.config import settings

logger = logging.getLogger(__name__)

MODEL_NAME = "player_projection"
MODEL_VERSION = "1.0.0"

# Feature columns for batter projections
BATTER_FEATURE_COLS = [
    "age", "age_adj", "weighted_pa",
    "feat_avg", "feat_obp", "feat_slg", "feat_ops", "feat_woba", "feat_xwoba",
    "feat_hr_rate", "feat_bb_rate", "feat_so_rate",
    "feat_avg_age_adj", "feat_woba_age_adj",
    "feat_woba_trend", "feat_hr_rate_trend",
]

# Feature columns for pitcher projections
PITCHER_FEATURE_COLS = [
    "age", "age_adj", "weighted_ip",
    "feat_era", "feat_fip", "feat_whip", "feat_k_pct", "feat_bb_pct",
    "feat_xera", "feat_hr_rate",
    "feat_era_age_adj", "feat_k_pct_age_adj",
    "feat_era_trend", "feat_k_pct_trend",
]


class PlayerProjectionModel:
    """Multi-target projection model for player stats."""

    def __init__(self):
        self.batter_models: dict[str, object] = {}
        self.pitcher_models: dict[str, object] = {}
        self.batter_scaler: StandardScaler | None = None
        self.pitcher_scaler: StandardScaler | None = None
        self._is_fitted = False

    def train_batter_models(
        self, features_df: pd.DataFrame, targets_df: pd.DataFrame
    ) -> dict:
        """Train batting projection models.

        features_df: DataFrame with BATTER_FEATURE_COLS
        targets_df: DataFrame with actual next-season stats
                    (columns: avg, hr, rbi, woba, war)
        """
        X = features_df[BATTER_FEATURE_COLS].fillna(0).values
        self.batter_scaler = StandardScaler()
        X_scaled = self.batter_scaler.fit_transform(X)

        metrics = {}

        # AVG: Ridge regression (stable for rate stats)
        if "avg" in targets_df.columns:
            y = targets_df["avg"].fillna(0.248).values
            model = Ridge(alpha=10.0)
            model.fit(X_scaled, y)
            self.batter_models["avg"] = model
            preds = model.predict(X_scaled)
            metrics["avg_mae"] = round(mean_absolute_error(y, preds), 4)

        # HR: XGBoost (handles count data well)
        if "hr" in targets_df.columns:
            y = targets_df["hr"].fillna(0).values
            model = XGBRegressor(
                n_estimators=200,
                max_depth=3,
                learning_rate=0.05,
                objective="count:poisson",
                random_state=42,
                n_jobs=-1,
            )
            model.fit(X, y, verbose=False)
            self.batter_models["hr"] = model
            preds = model.predict(X)
            metrics["hr_mae"] = round(mean_absolute_error(y, preds), 2)

        # RBI: XGBoost
        if "rbi" in targets_df.columns:
            y = targets_df["rbi"].fillna(0).values
            model = XGBRegressor(
                n_estimators=200,
                max_depth=3,
                learning_rate=0.05,
                random_state=42,
                n_jobs=-1,
            )
            model.fit(X, y, verbose=False)
            self.batter_models["rbi"] = model
            preds = model.predict(X)
            metrics["rbi_mae"] = round(mean_absolute_error(y, preds), 2)

        # wOBA: XGBoost
        if "woba" in targets_df.columns:
            y = targets_df["woba"].fillna(0.310).values
            model = XGBRegressor(
                n_estimators=200,
                max_depth=3,
                learning_rate=0.05,
                random_state=42,
                n_jobs=-1,
            )
            model.fit(X, y, verbose=False)
            self.batter_models["woba"] = model
            preds = model.predict(X)
            metrics["woba_mae"] = round(mean_absolute_error(y, preds), 4)

        # WAR: XGBoost
        if "war" in targets_df.columns:
            y = targets_df["war"].fillna(0).values
            model = XGBRegressor(
                n_estimators=200,
                max_depth=3,
                learning_rate=0.05,
                random_state=42,
                n_jobs=-1,
            )
            model.fit(X, y, verbose=False)
            self.batter_models["war"] = model
            preds = model.predict(X)
            metrics["war_mae"] = round(mean_absolute_error(y, preds), 2)

        self._is_fitted = True
        logger.info("Trained batter models: %s", metrics)
        return metrics

    def train_pitcher_models(
        self, features_df: pd.DataFrame, targets_df: pd.DataFrame
    ) -> dict:
        """Train pitching projection models.

        targets_df columns: era, woba_against, war
        """
        X = features_df[PITCHER_FEATURE_COLS].fillna(0).values
        self.pitcher_scaler = StandardScaler()
        X_scaled = self.pitcher_scaler.fit_transform(X)

        metrics = {}

        # ERA: Ridge regression
        if "era" in targets_df.columns:
            y = targets_df["era"].fillna(4.20).values
            model = Ridge(alpha=10.0)
            model.fit(X_scaled, y)
            self.pitcher_models["era"] = model
            preds = model.predict(X_scaled)
            metrics["era_mae"] = round(mean_absolute_error(y, preds), 3)

        # wOBA against: XGBoost
        if "woba_against" in targets_df.columns:
            y = targets_df["woba_against"].fillna(0.310).values
            model = XGBRegressor(
                n_estimators=200,
                max_depth=3,
                learning_rate=0.05,
                random_state=42,
                n_jobs=-1,
            )
            model.fit(X, y, verbose=False)
            self.pitcher_models["woba_against"] = model
            preds = model.predict(X)
            metrics["woba_against_mae"] = round(mean_absolute_error(y, preds), 4)

        # WAR: XGBoost
        if "war" in targets_df.columns:
            y = targets_df["war"].fillna(0).values
            model = XGBRegressor(
                n_estimators=200,
                max_depth=3,
                learning_rate=0.05,
                random_state=42,
                n_jobs=-1,
            )
            model.fit(X, y, verbose=False)
            self.pitcher_models["war"] = model
            preds = model.predict(X)
            metrics["war_mae"] = round(mean_absolute_error(y, preds), 2)

        self._is_fitted = True
        logger.info("Trained pitcher models: %s", metrics)
        return metrics

    def predict_batter(self, features_df: pd.DataFrame) -> pd.DataFrame:
        """Generate batter projections.

        Returns DataFrame with columns: player_id, projected_avg, projected_hr,
        projected_rbi, projected_woba, projected_war.
        """
        if not self.batter_models:
            raise RuntimeError("Batter models not trained. Call train_batter_models() first.")

        X = features_df[BATTER_FEATURE_COLS].fillna(0).values
        X_scaled = self.batter_scaler.transform(X)

        results = features_df[["player_id"]].copy()

        if "avg" in self.batter_models:
            preds = self.batter_models["avg"].predict(X_scaled)
            results["projected_avg"] = np.clip(preds, 0.100, 0.400).round(3)

        if "hr" in self.batter_models:
            preds = self.batter_models["hr"].predict(X)
            results["projected_hr"] = np.clip(preds, 0, 70).round(0).astype(int)

        if "rbi" in self.batter_models:
            preds = self.batter_models["rbi"].predict(X)
            results["projected_rbi"] = np.clip(preds, 0, 200).round(0).astype(int)

        if "woba" in self.batter_models:
            preds = self.batter_models["woba"].predict(X)
            results["projected_woba"] = np.clip(preds, 0.200, 0.500).round(3)

        if "war" in self.batter_models:
            preds = self.batter_models["war"].predict(X)
            results["projected_war"] = preds.round(1)

        return results

    def predict_pitcher(self, features_df: pd.DataFrame) -> pd.DataFrame:
        """Generate pitcher projections."""
        if not self.pitcher_models:
            raise RuntimeError("Pitcher models not trained.")

        X = features_df[PITCHER_FEATURE_COLS].fillna(0).values
        X_scaled = self.pitcher_scaler.transform(X)

        results = features_df[["player_id"]].copy()

        if "era" in self.pitcher_models:
            preds = self.pitcher_models["era"].predict(X_scaled)
            results["projected_era"] = np.clip(preds, 0.50, 10.0).round(2)

        if "woba_against" in self.pitcher_models:
            preds = self.pitcher_models["woba_against"].predict(X)
            results["projected_woba"] = np.clip(preds, 0.200, 0.500).round(3)

        if "war" in self.pitcher_models:
            preds = self.pitcher_models["war"].predict(X)
            results["projected_war"] = preds.round(1)

        return results

    def save(self, directory: str | None = None) -> str:
        """Save all model artifacts."""
        save_dir = directory or settings.model_artifacts_dir
        os.makedirs(save_dir, exist_ok=True)
        path = os.path.join(save_dir, f"{MODEL_NAME}.joblib")

        artifact = {
            "batter_models": self.batter_models,
            "pitcher_models": self.pitcher_models,
            "batter_scaler": self.batter_scaler,
            "pitcher_scaler": self.pitcher_scaler,
            "model_name": MODEL_NAME,
            "model_version": MODEL_VERSION,
        }
        joblib.dump(artifact, path)
        logger.info("Saved player projection models to %s", path)
        return path

    def load(self, directory: str | None = None) -> None:
        """Load model artifacts from disk."""
        load_dir = directory or settings.model_artifacts_dir
        path = os.path.join(load_dir, f"{MODEL_NAME}.joblib")

        if not os.path.exists(path):
            raise FileNotFoundError(f"Model not found at {path}")

        artifact = joblib.load(path)
        self.batter_models = artifact["batter_models"]
        self.pitcher_models = artifact["pitcher_models"]
        self.batter_scaler = artifact["batter_scaler"]
        self.pitcher_scaler = artifact["pitcher_scaler"]
        self._is_fitted = True
        logger.info("Loaded player projection models from %s", path)
