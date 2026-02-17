from pydantic import BaseModel


class MatchupStatsResponse(BaseModel):
    pitcher_id: int
    batter_id: int
    pitcher_name: str
    batter_name: str
    raw_pa: int
    raw_avg: float | None = None
    raw_obp: float | None = None
    raw_slg: float | None = None
    raw_woba: float | None = None
    shrunk_avg: float
    shrunk_obp: float
    shrunk_slg: float
    shrunk_woba: float
    shrinkage_weight: float
    platoon_adj: float
    sample_quality: str
    knn_used: bool


class LineupMatchupEntry(BaseModel):
    batter_id: int
    batter_name: str
    shrunk_woba: float
    raw_woba: float | None = None
    raw_pa: int
    sample_quality: str


class PitcherMatchupSummaryResponse(BaseModel):
    pitcher_id: int
    favorable: list[dict]
    neutral: list[dict]
    unfavorable: list[dict]
    total_matchups: int
