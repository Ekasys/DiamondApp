from datetime import date

from pydantic import BaseModel


class PlayerBase(BaseModel):
    mlb_id: int
    full_name: str
    position: str
    bats: str | None = None
    throws: str | None = None
    birth_date: date | None = None
    is_active: bool = True


class PlayerResponse(PlayerBase):
    id: int
    team_id: int | None = None

    model_config = {"from_attributes": True}


class BattingStatsResponse(BaseModel):
    season_year: int
    games: int
    pa: int
    ab: int
    hits: int
    hr: int
    rbi: int
    bb: int
    so: int
    avg: float | None = None
    obp: float | None = None
    slg: float | None = None
    ops: float | None = None
    woba: float | None = None
    wrc_plus: int | None = None
    xba: float | None = None
    xwoba: float | None = None
    war: float | None = None

    model_config = {"from_attributes": True}


class PitchingStatsResponse(BaseModel):
    season_year: int
    games: int
    gs: int
    ip: float
    wins: int
    losses: int
    saves: int
    era: float | None = None
    fip: float | None = None
    whip: float | None = None
    so: int
    bb: int
    k_pct: float | None = None
    bb_pct: float | None = None
    xera: float | None = None
    war: float | None = None

    model_config = {"from_attributes": True}


class PlayerDetailResponse(PlayerResponse):
    batting_stats: list[BattingStatsResponse] = []
    pitching_stats: list[PitchingStatsResponse] = []
