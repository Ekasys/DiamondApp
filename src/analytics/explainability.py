"""SHAP-based prediction explainability.

Explains individual game predictions using SHAP (SHapley Additive
exPlanations) values from the XGBoost component of the ensemble model.

Provides:
- Per-feature contribution to the home win probability
- Top factors favoring home/away team
- Human-readable explanations of why the model made its prediction
"""

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Lazy-load shap to avoid import overhead when not needed
_shap = None


def _get_shap():
    global _shap
    if _shap is None:
        try:
            import shap
            _shap = shap
        except ImportError:
            raise ImportError(
                "SHAP is required for explainability. "
                "Install it with: pip install shap"
            )
    return _shap


# ── Human-readable feature names ──────────────────────────────────
FEATURE_DISPLAY_NAMES = {
    # Team rolling stats
    "home_wins_last_10": "Home team last-10 wins",
    "home_losses_last_10": "Home team last-10 losses",
    "away_wins_last_10": "Away team last-10 wins",
    "away_losses_last_10": "Away team last-10 losses",
    "home_run_diff_last_10": "Home team run differential (10g)",
    "away_run_diff_last_10": "Away team run differential (10g)",
    "home_avg_rs_last_30": "Home team avg runs scored (30g)",
    "home_avg_ra_last_30": "Home team avg runs allowed (30g)",
    "away_avg_rs_last_30": "Away team avg runs scored (30g)",
    "away_avg_ra_last_30": "Away team avg runs allowed (30g)",
    "home_streak_count": "Home team streak length",
    "away_streak_count": "Away team streak length",
    "home_streak_is_win": "Home team on win streak",
    "away_streak_is_win": "Away team on win streak",
    "home_home_wins": "Home team's home wins",
    "home_home_losses": "Home team's home losses",
    "away_away_wins": "Away team's away wins",
    "away_away_losses": "Away team's away losses",
    "home_div_wins": "Home team division wins",
    "home_div_losses": "Home team division losses",
    "away_div_wins": "Away team division wins",
    "away_div_losses": "Away team division losses",
    # Starting pitcher
    "home_sp_era": "Home starter ERA",
    "home_sp_fip": "Home starter FIP",
    "home_sp_whip": "Home starter WHIP",
    "home_sp_k_pct": "Home starter K%",
    "home_sp_bb_pct": "Home starter BB%",
    "home_sp_ip": "Home starter innings pitched",
    "away_sp_era": "Away starter ERA",
    "away_sp_fip": "Away starter FIP",
    "away_sp_whip": "Away starter WHIP",
    "away_sp_k_pct": "Away starter K%",
    "away_sp_bb_pct": "Away starter BB%",
    "away_sp_ip": "Away starter innings pitched",
    # Team batting aggregates
    "home_team_avg_woba": "Home team avg wOBA",
    "home_team_avg_ops": "Home team avg OPS",
    "home_team_avg_xwoba": "Home team avg xwOBA",
    "home_team_total_hr": "Home team total HR",
    "away_team_avg_woba": "Away team avg wOBA",
    "away_team_avg_ops": "Away team avg OPS",
    "away_team_avg_xwoba": "Away team avg xwOBA",
    "away_team_total_hr": "Away team total HR",
    # Differentials
    "sp_era_diff": "Starter ERA advantage (home)",
    "sp_fip_diff": "Starter FIP advantage (home)",
    "team_woba_diff": "Team wOBA advantage (home)",
    "recent_form_diff": "Recent form advantage (home)",
    # Contextual
    "home_rest_days": "Home team rest days",
    "away_rest_days": "Away team rest days",
    "is_home": "Home field advantage",
}


@dataclass
class FeatureExplanation:
    """One feature's contribution to the prediction."""
    feature_name: str          # Internal column name
    display_name: str          # Human-readable name
    feature_value: float       # The feature's value for this game
    shap_value: float          # SHAP contribution (positive = favors home)
    direction: str             # "home" or "away" (who this factor favors)
    magnitude: str             # "strong", "moderate", "minor"


@dataclass
class PredictionExplanation:
    """Full explanation of a game prediction."""
    game_id: int | None
    home_win_prob: float
    base_probability: float     # Expected value (intercept/bias)
    top_home_factors: list[FeatureExplanation]
    top_away_factors: list[FeatureExplanation]
    all_factors: list[FeatureExplanation]
    narrative: str              # Human-readable summary


class PredictionExplainer:
    """Explains game predictions using SHAP values."""

    def __init__(self, model):
        """Initialize with a loaded GameOutcomeModel instance."""
        if not model._is_fitted:
            raise RuntimeError("Model must be fitted before explaining.")
        self.model = model
        self._explainer = None

    def _get_explainer(self):
        """Lazy-build SHAP TreeExplainer for the XGBoost model."""
        if self._explainer is None:
            shap = _get_shap()
            self._explainer = shap.TreeExplainer(self.model.xgb_model)
        return self._explainer

    def explain_prediction(
        self,
        features: dict,
        game_id: int | None = None,
        top_n: int = 5,
    ) -> PredictionExplanation:
        """Explain a single game prediction.

        Args:
            features: Dict of feature values (same keys as GAME_FEATURE_COLUMNS)
            game_id: Optional game ID for reference
            top_n: Number of top factors to highlight per side

        Returns:
            PredictionExplanation with SHAP-based feature contributions.
        """
        explainer = self._get_explainer()

        # Build single-row DataFrame
        df = pd.DataFrame([features])
        X = df[self.model.feature_columns].fillna(0).values

        # Get SHAP values (for class 1 = home win)
        shap_values = explainer.shap_values(X)

        # Handle different SHAP output formats
        if isinstance(shap_values, list):
            # Binary classification: [class_0_shap, class_1_shap]
            sv = shap_values[1][0]
        elif len(shap_values.shape) == 3:
            sv = shap_values[0, :, 1]
        else:
            sv = shap_values[0]

        base_value = explainer.expected_value
        if isinstance(base_value, (list, np.ndarray)):
            base_value = float(base_value[1] if len(base_value) > 1 else base_value[0])

        # Get the actual ensemble prediction
        home_prob = self.model.predict_single(features)

        # Build explanations for each feature
        all_factors = []
        for i, col in enumerate(self.model.feature_columns):
            sv_val = float(sv[i])
            feat_val = float(X[0][i])

            abs_sv = abs(sv_val)
            if abs_sv >= 0.05:
                magnitude = "strong"
            elif abs_sv >= 0.02:
                magnitude = "moderate"
            else:
                magnitude = "minor"

            all_factors.append(FeatureExplanation(
                feature_name=col,
                display_name=FEATURE_DISPLAY_NAMES.get(col, col.replace("_", " ").title()),
                feature_value=round(feat_val, 4),
                shap_value=round(sv_val, 4),
                direction="home" if sv_val > 0 else "away",
                magnitude=magnitude,
            ))

        # Sort by absolute SHAP value
        all_factors.sort(key=lambda f: abs(f.shap_value), reverse=True)

        # Split into home vs away factors
        home_factors = [f for f in all_factors if f.direction == "home"]
        away_factors = [f for f in all_factors if f.direction == "away"]

        top_home = home_factors[:top_n]
        top_away = away_factors[:top_n]

        # Build narrative
        narrative = self._build_narrative(home_prob, top_home, top_away)

        return PredictionExplanation(
            game_id=game_id,
            home_win_prob=round(home_prob, 3),
            base_probability=round(base_value, 3),
            top_home_factors=top_home,
            top_away_factors=top_away,
            all_factors=all_factors[:20],  # Keep top 20
            narrative=narrative,
        )

    def explain_batch(
        self,
        features_list: list[dict],
        game_ids: list[int] | None = None,
    ) -> list[PredictionExplanation]:
        """Explain multiple predictions efficiently."""
        results = []
        for i, features in enumerate(features_list):
            gid = game_ids[i] if game_ids else None
            results.append(self.explain_prediction(features, game_id=gid))
        return results

    def _build_narrative(
        self,
        home_prob: float,
        top_home: list[FeatureExplanation],
        top_away: list[FeatureExplanation],
    ) -> str:
        """Build a human-readable narrative explaining the prediction."""
        pct = int(home_prob * 100)

        if home_prob >= 0.60:
            strength = "strongly favors"
        elif home_prob >= 0.55:
            strength = "slightly favors"
        elif home_prob >= 0.45:
            strength = "is roughly even, slightly leaning toward"
        elif home_prob >= 0.40:
            strength = "slightly favors the away team over"
        else:
            strength = "strongly favors the away team over"

        parts = [f"The model {strength} the home team ({pct}% win probability)."]

        if top_home:
            home_reasons = [f.display_name for f in top_home[:3]]
            parts.append(
                f"Key factors favoring the home team: {', '.join(home_reasons)}."
            )

        if top_away:
            away_reasons = [f.display_name for f in top_away[:3]]
            parts.append(
                f"Key factors favoring the away team: {', '.join(away_reasons)}."
            )

        return " ".join(parts)
