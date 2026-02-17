from sqlalchemy.ext.asyncio import AsyncSession

from src.db.repositories import team_repo
from src.schemas.team import TeamResponse, TeamWithTrend


async def get_all_teams(session: AsyncSession) -> list[TeamResponse]:
    teams = await team_repo.get_all_teams(session)
    return [TeamResponse.model_validate(t) for t in teams]


async def get_team_detail(session: AsyncSession, team_id: int) -> TeamWithTrend | None:
    team = await team_repo.get_team_by_id(session, team_id)
    if not team:
        return None

    daily = await team_repo.get_team_daily_stats(session, team_id)

    return TeamWithTrend(
        id=team.id,
        mlb_id=team.mlb_id,
        name=team.name,
        abbreviation=team.abbreviation,
        league=team.league,
        division=team.division,
        ballpark_name=team.ballpark_name,
        is_active=team.is_active,
        wins_last_10=daily.wins_last_10 if daily else None,
        losses_last_10=daily.losses_last_10 if daily else None,
        streak_type=daily.streak_type if daily else None,
        streak_count=daily.streak_count if daily else None,
        run_diff_last_10=daily.run_diff_last_10 if daily else None,
        home_record_wins=daily.home_record_wins if daily else None,
        home_record_losses=daily.home_record_losses if daily else None,
        away_record_wins=daily.away_record_wins if daily else None,
        away_record_losses=daily.away_record_losses if daily else None,
        division_wins=daily.division_wins if daily else None,
        division_losses=daily.division_losses if daily else None,
        avg_runs_scored_last_30=daily.avg_runs_scored_last_30 if daily else None,
        avg_runs_allowed_last_30=daily.avg_runs_allowed_last_30 if daily else None,
    )
