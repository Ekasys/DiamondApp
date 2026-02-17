from pydantic import BaseModel


class PitchArsenalEntry(BaseModel):
    pitch_type: str
    pitch_type_name: str
    pitch_count: int
    usage_pct: float
    avg_velocity: float | None = None
    max_velocity: float | None = None
    avg_spin_rate: int | None = None
    avg_pfx_x: float | None = None
    avg_pfx_z: float | None = None
    whiff_pct: float | None = None
    xwoba_against: float | None = None


class PitchArsenalResponse(BaseModel):
    player_id: int
    season_year: int
    pitches: list[PitchArsenalEntry]


class RegressionCandidate(BaseModel):
    player_id: int
    full_name: str
    avg: float | None = None
    xba: float | None = None
    woba: float
    xwoba: float
    delta: float
    pa: int


class RegressionCandidatesResponse(BaseModel):
    season_year: int
    threshold: float
    overperformers: list[RegressionCandidate]
    underperformers: list[RegressionCandidate]


class ExpectedStatsLeaderEntry(BaseModel):
    player_id: int
    xba: float | None = None
    xwoba: float | None = None
    pa_events: int


class WPAPlayEntry(BaseModel):
    at_bat_number: int
    inning: int
    half: str
    batter_id: int
    pitcher_id: int
    event: str
    win_prob_before: float
    win_prob_after: float
    wpa: float


class WPAGameResponse(BaseModel):
    game_id: int
    plays: list[WPAPlayEntry]


class WPALeaderEntry(BaseModel):
    player_id: int
    wpa: float


class WPALeadersResponse(BaseModel):
    game_id: int
    positive: list[WPALeaderEntry]
    negative: list[WPALeaderEntry]


class TeamTrendResponse(BaseModel):
    team_id: int
    team_name: str
    wins_last_10: int
    losses_last_10: int
    streak_type: str | None = None
    streak_count: int
    run_diff_last_10: int
    home_record_wins: int
    home_record_losses: int
    away_record_wins: int
    away_record_losses: int
    division_wins: int
    division_losses: int
    avg_runs_scored_last_30: float | None = None
    avg_runs_allowed_last_30: float | None = None


class ArsenalLeaderEntry(BaseModel):
    player_id: int
    pitch_count: int
    avg_velocity: float | None = None
    avg_spin_rate: int | None = None
    whiff_pct: float | None = None
    xwoba_against: float | None = None
