from pydantic import BaseModel


class FeatureExplanationResponse(BaseModel):
    feature_name: str
    display_name: str
    feature_value: float
    shap_value: float
    direction: str
    magnitude: str


class PredictionExplanationResponse(BaseModel):
    game_id: int | None = None
    home_win_prob: float
    base_probability: float
    top_home_factors: list[FeatureExplanationResponse]
    top_away_factors: list[FeatureExplanationResponse]
    all_factors: list[FeatureExplanationResponse]
    narrative: str
