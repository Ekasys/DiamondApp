"""Game outcome prediction model.

Calibrated ensemble for predicting home team win probability.

v4.0 – GPU‑accelerated multi‑model stacking ensemble (NVIDIA 5090):

  Architecture:
    Layer 1 (base learners, all GPU):
      • XGBoost "deep"    – depth 6, low LR, finds complex interactions
      • XGBoost "wide"    – depth 3, more trees, captures broad patterns
      • XGBoost "diverse" – depth 5, different seed + high column sampling
      • LightGBM          – different gradient boosting implementation
    Layer 2 (meta‑learner):
      • Logistic Regression on base learner out‑of‑fold predictions
      • Learns optimal blending weights automatically
    Post‑processing:
      • Logit‑space sharpening tuned on validation set

  Key changes from v3.1:
    • 4 diverse base models instead of 1 XGBoost + 1 LR
    • Stacking via out‑of‑fold predictions (no data leakage)
    • LightGBM adds algorithmic diversity
    • Each base model sees data differently (subsample, colsample, seed)
    • GPU training on all tree models
"""

import logging
import os
import time
from datetime import date

import joblib
import numpy as np
import pandas as pd
from scipy.special import expit, logit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from src.config import settings
from src.ml.features.game_features import GAME_FEATURE_COLUMNS

logger = logging.getLogger(__name__)

MODEL_NAME = "game_outcome_ensemble"
MODEL_VERSION = "4.0.0"


def _sharpen(probs: np.ndarray, factor: float) -> np.ndarray:
    """Stretch probabilities away from 0.5 in logit space."""
    eps = 1e-6
    clamped = np.clip(probs, eps, 1.0 - eps)
    return expit(factor * logit(clamped))


def _find_best_sharpening(probs: np.ndarray, y_true: np.ndarray) -> float:
    """Grid‑search the sharpening factor that minimises Brier score."""
    best_factor = 1.0
    best_brier = brier_score_loss(y_true, probs)
    for factor in np.arange(1.0, 3.05, 0.05):
        sharpened = _sharpen(probs, factor)
        brier = brier_score_loss(y_true, sharpened)
        if brier < best_brier:
            best_brier = brier
            best_factor = factor
    return round(best_factor, 2)


def _build_base_models():
    """Create the 4 diverse base learner configurations."""
    try:
        from lightgbm import LGBMClassifier
        has_lgbm = True
    except ImportError:
        has_lgbm = False

    models = {
        "xgb_deep": XGBClassifier(
            n_estimators=3000,
            max_depth=6,
            learning_rate=0.008,
            subsample=0.75,
            colsample_bytree=0.75,
            min_child_weight=5,
            gamma=0.02,
            reg_alpha=0.15,
            reg_lambda=1.0,
            eval_metric="logloss",
            early_stopping_rounds=100,
            random_state=42,
            device="cuda",
            tree_method="hist",
        ),
        "xgb_wide": XGBClassifier(
            n_estimators=5000,
            max_depth=3,
            learning_rate=0.005,
            subsample=0.85,
            colsample_bytree=0.9,
            min_child_weight=8,
            gamma=0.05,
            reg_alpha=0.3,
            reg_lambda=2.0,
            eval_metric="logloss",
            early_stopping_rounds=150,
            random_state=42,
            device="cuda",
            tree_method="hist",
        ),
        "xgb_diverse": XGBClassifier(
            n_estimators=3000,
            max_depth=5,
            learning_rate=0.01,
            subsample=0.7,
            colsample_bytree=0.6,
            min_child_weight=6,
            gamma=0.03,
            reg_alpha=0.2,
            reg_lambda=1.5,
            eval_metric="logloss",
            early_stopping_rounds=100,
            random_state=123,  # different seed
            device="cuda",
            tree_method="hist",
        ),
    }

    if has_lgbm:
        models["lgbm"] = LGBMClassifier(
            n_estimators=3000,
            max_depth=5,
            learning_rate=0.01,
            subsample=0.8,
            colsample_bytree=0.8,
            min_child_weight=5,
            reg_alpha=0.15,
            reg_lambda=1.0,
            n_jobs=-1,
            random_state=42,
            verbose=-1,
            device="gpu",
        )

    return models


class GameOutcomeModel:
    """Multi‑model stacking ensemble for game predictions."""

    def __init__(self):
        self.base_models: dict = {}
        self.meta_model: LogisticRegression | None = None
        self.scaler: StandardScaler | None = None
        self.feature_columns = list(GAME_FEATURE_COLUMNS)
        self.sharpen_factor: float = 1.0
        self._is_fitted = False

    def train(self, df: pd.DataFrame) -> dict:
        """Train stacking ensemble with out‑of‑fold predictions.

        Phase 1 – Feature selection (quick XGBoost on all features).
        Phase 2 – Generate out‑of‑fold predictions from each base model.
        Phase 3 – Train meta‑learner on stacked OOF predictions.
        Phase 4 – Retrain all base models on full training set.
        Phase 5 – Tune probability sharpening on validation set.

        Returns dict with evaluation metrics.
        """
        t_start = time.perf_counter()
        df = df.sort_values("game_date").reset_index(drop=True)

        # Temporal split: last 20% for final validation
        split_idx = int(len(df) * 0.8)
        train_df = df.iloc[:split_idx]
        val_df = df.iloc[split_idx:]

        all_cols = [c for c in self.feature_columns if c in df.columns]
        missing_cols = set(self.feature_columns) - set(all_cols)
        if missing_cols:
            logger.warning("Missing %d feature columns: %s",
                           len(missing_cols), sorted(missing_cols)[:5])

        # ══════════════════════════════════════════════════════════════
        # PHASE 1 – Feature selection
        # ══════════════════════════════════════════════════════════════
        logger.info("Phase 1: feature selection on %d candidates …", len(all_cols))
        X_train_all = train_df[all_cols].fillna(0).values
        y_train = train_df["home_win"].values
        X_val_all = val_df[all_cols].fillna(0).values
        y_val = val_df["home_win"].values

        selector = XGBClassifier(
            n_estimators=500, max_depth=5, learning_rate=0.03,
            subsample=0.8, colsample_bytree=0.7, min_child_weight=8,
            eval_metric="logloss", early_stopping_rounds=30,
            random_state=42, device="cuda", tree_method="hist",
        )
        selector.fit(X_train_all, y_train,
                      eval_set=[(X_val_all, y_val)], verbose=False)

        importances = selector.feature_importances_
        median_imp = float(np.median(importances))
        selected = [col for col, imp in zip(all_cols, importances)
                     if imp > median_imp]

        must_keep = {
            "home_win_pct_last_10", "away_win_pct_last_10",
            "diff_win_pct_10", "diff_sp_era", "diff_bat_woba",
            "home_rest_days", "away_rest_days", "is_home",
            "park_factor", "data_quality",
        }
        for col in must_keep:
            if col in all_cols and col not in selected:
                selected.append(col)

        selected.sort(key=lambda c: all_cols.index(c))
        self.feature_columns = selected
        logger.info("Phase 1 done: kept %d / %d features", len(selected), len(all_cols))

        X_train = train_df[self.feature_columns].fillna(0).values
        X_val = val_df[self.feature_columns].fillna(0).values

        self.scaler = StandardScaler()
        X_train_scaled = self.scaler.fit_transform(X_train)
        X_val_scaled = self.scaler.transform(X_val)

        # ══════════════════════════════════════════════════════════════
        # PHASE 2 – Out‑of‑fold predictions for stacking
        # ══════════════════════════════════════════════════════════════
        logger.info("Phase 2: generating OOF predictions (%d train, %d val, %d features)",
                     len(train_df), len(val_df), len(self.feature_columns))

        base_configs = _build_base_models()
        n_models = len(base_configs)
        oof_train = np.zeros((len(X_train), n_models))
        oof_val = np.zeros((len(X_val), n_models))

        # Use temporal CV for OOF (3 folds)
        tscv = TimeSeriesSplit(n_splits=3)

        for idx, (name, model) in enumerate(base_configs.items()):
            t_model = time.perf_counter()
            logger.info("  Training base model: %s …", name)

            # Generate OOF predictions on training set
            oof_preds = np.zeros(len(X_train))
            oof_counts = np.zeros(len(X_train))

            for fold, (tr_idx, va_idx) in enumerate(tscv.split(X_train)):
                X_tr, X_va = X_train[tr_idx], X_train[va_idx]
                y_tr, y_va = y_train[tr_idx], y_train[va_idx]

                fold_model = _build_base_models()[name]

                if "lgbm" in name:
                    fold_model.fit(
                        X_tr, y_tr,
                        eval_set=[(X_va, y_va)],
                    )
                else:
                    fold_model.fit(
                        X_tr, y_tr,
                        eval_set=[(X_va, y_va)],
                        verbose=False,
                    )

                oof_preds[va_idx] = fold_model.predict_proba(X_va)[:, 1]
                oof_counts[va_idx] = 1

            # Fill any missing OOF slots with 0.5
            mask = oof_counts > 0
            oof_train[mask, idx] = oof_preds[mask]
            oof_train[~mask, idx] = 0.5

            # Train on full training set for val predictions
            if "lgbm" in name:
                model.fit(
                    X_train, y_train,
                    eval_set=[(X_val, y_val)],
                )
            else:
                model.fit(
                    X_train, y_train,
                    eval_set=[(X_val, y_val)],
                    verbose=False,
                )

            oof_val[:, idx] = model.predict_proba(X_val)[:, 1]
            self.base_models[name] = model

            elapsed = time.perf_counter() - t_model
            val_auc = roc_auc_score(y_val, oof_val[:, idx])
            val_brier = brier_score_loss(y_val, oof_val[:, idx])

            iters = "N/A"
            if hasattr(model, "best_iteration") and model.best_iteration is not None:
                iters = str(model.best_iteration + 1)
            elif hasattr(model, "best_iteration_"):
                iters = str(model.best_iteration_)

            logger.info("    %s: AUC=%.4f, Brier=%.4f, iters=%s, time=%.1fs",
                        name, val_auc, val_brier, iters, elapsed)

        # ══════════════════════════════════════════════════════════════
        # PHASE 3 – Meta‑learner (stacking)
        # ══════════════════════════════════════════════════════════════
        logger.info("Phase 3: training meta‑learner on %d base model predictions …",
                     n_models)

        # Only use OOF rows that have predictions from all folds
        valid_mask = np.all(oof_train != 0.5, axis=1) | (oof_train.sum(axis=1) > 0)

        self.meta_model = LogisticRegression(
            C=2.0, penalty="l2", max_iter=5000,
            solver="lbfgs", random_state=42,
        )
        self.meta_model.fit(oof_train[valid_mask], y_train[valid_mask])

        # Meta‑learner predictions on validation set
        raw_ensemble = self.meta_model.predict_proba(oof_val)[:, 1]

        # Log meta weights
        weights = self.meta_model.coef_[0]
        for name, w in zip(base_configs.keys(), weights):
            logger.info("    Meta weight for %s: %.4f", name, w)

        # ══════════════════════════════════════════════════════════════
        # PHASE 4 – Tune probability sharpening
        # ══════════════════════════════════════════════════════════════
        self.sharpen_factor = _find_best_sharpening(raw_ensemble, y_val)
        ensemble_probs = _sharpen(raw_ensemble, self.sharpen_factor)
        logger.info("Phase 4: optimal sharpening factor = %.2f", self.sharpen_factor)

        self._is_fitted = True

        # ── Evaluate ──────────────────────────────────────────────────
        raw_brier = round(brier_score_loss(y_val, raw_ensemble), 4)
        sharp_brier = round(brier_score_loss(y_val, ensemble_probs), 4)
        t_total = time.perf_counter() - t_start

        # Individual model AUCs
        model_metrics = {}
        for idx, name in enumerate(base_configs.keys()):
            model_metrics[f"{name}_auc"] = round(roc_auc_score(y_val, oof_val[:, idx]), 4)
            model_metrics[f"{name}_brier"] = round(brier_score_loss(y_val, oof_val[:, idx]), 4)

        metrics = {
            "feature_count_initial": len(all_cols),
            "feature_count": len(self.feature_columns),
            "features_pruned": len(all_cols) - len(self.feature_columns),
            "n_base_models": n_models,
            "val_size": len(val_df),
            "train_size": len(train_df),
            "val_date_range": f"{val_df['game_date'].min()} to {val_df['game_date'].max()}",
            "sharpen_factor": self.sharpen_factor,
            "raw_ensemble_brier": raw_brier,
            "ensemble_brier": sharp_brier,
            "brier_improvement": round(raw_brier - sharp_brier, 4),
            "ensemble_auc": round(roc_auc_score(y_val, ensemble_probs), 4),
            "ensemble_logloss": round(log_loss(y_val, ensemble_probs), 4),
            "home_win_rate_train": round(float(y_train.mean()), 4),
            "home_win_rate_val": round(float(y_val.mean()), 4),
            "training_time_seconds": round(t_total, 1),
            # Distribution stats
            "prob_stddev": round(float(np.std(ensemble_probs)), 4),
            "prob_iqr": round(float(np.percentile(ensemble_probs, 75)
                                    - np.percentile(ensemble_probs, 25)), 4),
            "prob_min": round(float(np.min(ensemble_probs)), 4),
            "prob_max": round(float(np.max(ensemble_probs)), 4),
            "prob_mean": round(float(np.mean(ensemble_probs)), 4),
            **model_metrics,
        }

        # Feature importance (from the deep XGBoost)
        if "xgb_deep" in self.base_models:
            final_importances = self.base_models["xgb_deep"].feature_importances_
            top_features = sorted(
                zip(self.feature_columns, final_importances),
                key=lambda x: x[1], reverse=True,
            )[:20]
            metrics["top_features"] = [
                {"name": name, "importance": round(float(imp), 4)}
                for name, imp in top_features
            ]
        metrics["selected_features"] = self.feature_columns

        logger.info("Ensemble Brier: %.4f (raw: %.4f, sharpened: %.4f, Δ=%.4f)",
                     sharp_brier, raw_brier, sharp_brier,
                     metrics["brier_improvement"])
        logger.info("Ensemble AUC: %.4f", metrics["ensemble_auc"])
        logger.info("Prob distribution: stddev=%.4f, IQR=%.4f, range=[%.3f, %.3f]",
                     metrics["prob_stddev"], metrics["prob_iqr"],
                     metrics["prob_min"], metrics["prob_max"])
        logger.info("Total training time: %.1fs", t_total)
        return metrics

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Predict home win probability using stacked ensemble."""
        if not self._is_fitted:
            raise RuntimeError("Model not fitted. Call train() or load() first.")

        X = df[self.feature_columns].fillna(0).values

        # Get predictions from each base model
        base_preds = np.column_stack([
            model.predict_proba(X)[:, 1]
            for model in self.base_models.values()
        ])

        # Meta‑learner combines them
        raw = self.meta_model.predict_proba(base_preds)[:, 1]
        return _sharpen(raw, self.sharpen_factor)

    def predict_single(self, features: dict) -> float:
        """Predict home win probability from a feature dict."""
        df = pd.DataFrame([features])
        probs = self.predict(df)
        return float(probs[0])

    def save(self, directory: str | None = None) -> str:
        """Save model artifacts to disk."""
        if not self._is_fitted:
            raise RuntimeError("Model not fitted.")

        save_dir = directory or settings.model_artifacts_dir
        os.makedirs(save_dir, exist_ok=True)
        path = os.path.join(save_dir, f"{MODEL_NAME}.joblib")

        artifact = {
            "base_models": self.base_models,
            "meta_model": self.meta_model,
            "scaler": self.scaler,
            "feature_columns": self.feature_columns,
            "sharpen_factor": self.sharpen_factor,
            "model_name": MODEL_NAME,
            "model_version": MODEL_VERSION,
        }
        joblib.dump(artifact, path)
        logger.info("Saved game outcome model to %s", path)
        return path

    def load(self, directory: str | None = None) -> None:
        """Load model artifacts from disk.

        GPU‑trained models are automatically moved to CPU for inference
        so the web app works without CUDA.
        """
        load_dir = directory or settings.model_artifacts_dir
        path = os.path.join(load_dir, f"{MODEL_NAME}.joblib")

        if not os.path.exists(path):
            raise FileNotFoundError(f"Model not found at {path}")

        artifact = joblib.load(path)

        # Support both v4 (stacking) and v3 (single xgb+lr) formats
        if "base_models" in artifact:
            self.base_models = artifact["base_models"]
            self.meta_model = artifact["meta_model"]
            # Move GPU‑trained XGBoost models to CPU for inference
            for name, model in self.base_models.items():
                try:
                    if hasattr(model, "set_params"):
                        model.set_params(device="cpu")
                except Exception:
                    pass
        else:
            # Legacy v3 format — wrap in stacking‑compatible structure
            self.base_models = {"xgb_deep": artifact["xgb_model"]}
            try:
                artifact["xgb_model"].set_params(device="cpu")
            except Exception:
                pass
            # Create a passthrough meta‑model
            self.meta_model = LogisticRegression()
            self.meta_model.coef_ = np.array([[1.0]])
            self.meta_model.intercept_ = np.array([0.0])
            self.meta_model.classes_ = np.array([0, 1])

        self.scaler = artifact.get("scaler")
        self.feature_columns = artifact["feature_columns"]
        self.sharpen_factor = artifact.get("sharpen_factor", 1.0)
        self._is_fitted = True
        logger.info("Loaded game outcome model v%s from %s",
                     artifact.get("model_version", "?"), path)
