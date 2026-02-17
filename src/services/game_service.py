from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models.game import Game
from src.db.repositories import game_repo
from src.schemas.game import GameDetailResponse, GameResponse


async def get_games_for_date(session: AsyncSession, game_date: date) -> list[GameDetailResponse]:
    games = await game_repo.get_games_by_date(session, game_date)
    results = []
    for g in games:
        detail = GameDetailResponse(
            id=g.id,
            mlb_game_pk=g.mlb_game_pk,
            season_year=g.season_year,
            game_date=g.game_date,
            game_type=g.game_type,
            status=g.status,
            venue_name=g.venue_name,
            home_score=g.home_score,
            away_score=g.away_score,
            home_team_id=g.home_team_id,
            away_team_id=g.away_team_id,
            home_starter_id=g.home_starter_id,
            away_starter_id=g.away_starter_id,
            home_win_probability_pre=g.home_win_probability_pre,
            home_team_name=g.home_team.name if g.home_team else None,
            away_team_name=g.away_team.name if g.away_team else None,
            home_team_abbrev=g.home_team.abbreviation if g.home_team else None,
            away_team_abbrev=g.away_team.abbreviation if g.away_team else None,
            home_team_mlb_id=g.home_team.mlb_id if g.home_team else None,
            away_team_mlb_id=g.away_team.mlb_id if g.away_team else None,
            home_starter_name=g.home_starter.full_name if g.home_starter else None,
            away_starter_name=g.away_starter.full_name if g.away_starter else None,
        )
        results.append(detail)
    return results


async def get_game_detail(session: AsyncSession, game_id: int) -> GameDetailResponse | None:
    g = await game_repo.get_game_by_id(session, game_id)
    if not g:
        return None
    return GameDetailResponse(
        id=g.id,
        mlb_game_pk=g.mlb_game_pk,
        season_year=g.season_year,
        game_date=g.game_date,
        game_type=g.game_type,
        status=g.status,
        venue_name=g.venue_name,
        home_score=g.home_score,
        away_score=g.away_score,
        home_team_id=g.home_team_id,
        away_team_id=g.away_team_id,
        home_starter_id=g.home_starter_id,
        away_starter_id=g.away_starter_id,
        home_win_probability_pre=g.home_win_probability_pre,
        home_team_name=g.home_team.name if g.home_team else None,
        away_team_name=g.away_team.name if g.away_team else None,
        home_starter_name=g.home_starter.full_name if g.home_starter else None,
        away_starter_name=g.away_starter.full_name if g.away_starter else None,
    )


async def get_team_schedule(
    session: AsyncSession, team_id: int, start_date: date, end_date: date
) -> list[GameDetailResponse]:
    """Get team schedule in date range."""
    games = await game_repo.get_team_schedule(session, team_id, start_date, end_date)
    results = []
    for g in games:
        detail = GameDetailResponse(
            id=g.id,
            mlb_game_pk=g.mlb_game_pk,
            season_year=g.season_year,
            game_date=g.game_date,
            game_type=g.game_type,
            status=g.status,
            venue_name=g.venue_name,
            home_score=g.home_score,
            away_score=g.away_score,
            home_team_id=g.home_team_id,
            away_team_id=g.away_team_id,
            home_starter_id=g.home_starter_id,
            away_starter_id=g.away_starter_id,
            home_win_probability_pre=g.home_win_probability_pre,
            home_team_name=g.home_team.name if g.home_team else None,
            away_team_name=g.away_team.name if g.away_team else None,
            home_team_abbrev=g.home_team.abbreviation if g.home_team else None,
            away_team_abbrev=g.away_team.abbreviation if g.away_team else None,
            home_team_mlb_id=g.home_team.mlb_id if g.home_team else None,
            away_team_mlb_id=g.away_team.mlb_id if g.away_team else None,
            home_starter_name=g.home_starter.full_name if g.home_starter else None,
            away_starter_name=g.away_starter.full_name if g.away_starter else None,
        )
        results.append(detail)
    return results


async def get_weekly_schedule(
    session: AsyncSession, start_date: date
) -> dict:
    """Get weekly schedule grouped by date."""
    end_date = start_date + timedelta(days=6)
    games = await game_repo.get_weekly_schedule(session, start_date, end_date)

    by_date = defaultdict(list)
    for g in games:
        by_date[g.game_date].append(GameDetailResponse(
            id=g.id,
            mlb_game_pk=g.mlb_game_pk,
            season_year=g.season_year,
            game_date=g.game_date,
            game_type=g.game_type,
            status=g.status,
            venue_name=g.venue_name,
            home_score=g.home_score,
            away_score=g.away_score,
            home_team_id=g.home_team_id,
            away_team_id=g.away_team_id,
            home_starter_id=g.home_starter_id,
            away_starter_id=g.away_starter_id,
            home_win_probability_pre=g.home_win_probability_pre,
            home_team_name=g.home_team.name if g.home_team else None,
            away_team_name=g.away_team.name if g.away_team else None,
            home_team_abbrev=g.home_team.abbreviation if g.home_team else None,
            away_team_abbrev=g.away_team.abbreviation if g.away_team else None,
            home_team_mlb_id=g.home_team.mlb_id if g.home_team else None,
            away_team_mlb_id=g.away_team.mlb_id if g.away_team else None,
            home_starter_name=None,
            away_starter_name=None,
        ))

    # Build list of dates in the week
    dates = []
    for i in range(7):
        d = start_date + timedelta(days=i)
        dates.append({
            "date": d,
            "games": by_date.get(d, []),
            "game_count": len(by_date.get(d, [])),
        })

    return {
        "start_date": start_date,
        "end_date": end_date,
        "dates": dates,
    }
