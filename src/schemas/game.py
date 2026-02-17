from datetime import date

from pydantic import BaseModel


class GameBase(BaseModel):
    mlb_game_pk: int
    season_year: int
    game_date: date
    game_type: str
    status: str
    venue_name: str | None = None
    home_score: int | None = None
    away_score: int | None = None


class GameResponse(GameBase):
    id: int
    home_team_id: int
    away_team_id: int
    home_starter_id: int | None = None
    away_starter_id: int | None = None
    home_win_probability_pre: float | None = None

    model_config = {"from_attributes": True}


class GameDetailResponse(GameResponse):
    home_team_name: str | None = None
    away_team_name: str | None = None
    home_team_abbrev: str | None = None
    away_team_abbrev: str | None = None
    home_team_mlb_id: int | None = None
    away_team_mlb_id: int | None = None
    home_starter_name: str | None = None
    away_starter_name: str | None = None
