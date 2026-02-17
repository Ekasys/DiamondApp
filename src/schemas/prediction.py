from datetime import datetime

from pydantic import BaseModel


class PredictionResponse(BaseModel):
    id: int
    game_id: int
    model_name: str
    model_version: str
    home_win_probability: float
    predicted_total_runs: float | None = None
    confidence_score: float | None = None
    feature_snapshot: dict | None = None
    predicted_at: datetime
    actual_outcome: str | None = None

    model_config = {"from_attributes": True}


class PlayerProjectionResponse(BaseModel):
    id: int
    player_id: int
    season_year: int
    model_name: str
    projected_avg: float | None = None
    projected_hr: int | None = None
    projected_rbi: int | None = None
    projected_era: float | None = None
    projected_woba: float | None = None
    projected_war: float | None = None
    predicted_at: datetime

    model_config = {"from_attributes": True}
