from pydantic import BaseModel


class TeamBase(BaseModel):
    mlb_id: int
    name: str
    abbreviation: str
    league: str
    division: str
    ballpark_name: str | None = None
    is_active: bool = True


class TeamResponse(TeamBase):
    id: int

    model_config = {"from_attributes": True}


class TeamWithTrend(TeamResponse):
    wins_last_10: int | None = None
    losses_last_10: int | None = None
    streak_type: str | None = None
    streak_count: int | None = None
    run_diff_last_10: int | None = None
    home_record_wins: int | None = None
    home_record_losses: int | None = None
    away_record_wins: int | None = None
    away_record_losses: int | None = None
    division_wins: int | None = None
    division_losses: int | None = None
    avg_runs_scored_last_30: float | None = None
    avg_runs_allowed_last_30: float | None = None
