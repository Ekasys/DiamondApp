from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.db.models.team import Team
from src.db.models.team_daily_stats import TeamDailyStats


async def get_all_teams(session: AsyncSession) -> list[Team]:
    stmt = select(Team).where(Team.is_active == True).order_by(Team.name)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_team_by_id(session: AsyncSession, team_id: int) -> Team | None:
    stmt = (
        select(Team)
        .options(selectinload(Team.players))
        .where(Team.id == team_id)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_team_daily_stats(
    session: AsyncSession, team_id: int, game_date: date | None = None
) -> TeamDailyStats | None:
    if game_date is None:
        game_date = date.today()
    stmt = (
        select(TeamDailyStats)
        .where(TeamDailyStats.team_id == team_id)
        .order_by(TeamDailyStats.game_date.desc())
        .limit(1)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()
