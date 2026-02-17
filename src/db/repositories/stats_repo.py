from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models.stats import BattingStatsSeason, PitchingStatsSeason


async def get_batting_stats(
    session: AsyncSession, player_id: int, season_year: int | None = None
) -> list[BattingStatsSeason]:
    stmt = select(BattingStatsSeason).where(BattingStatsSeason.player_id == player_id)
    if season_year:
        stmt = stmt.where(BattingStatsSeason.season_year == season_year)
    stmt = stmt.order_by(BattingStatsSeason.season_year.desc())
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_pitching_stats(
    session: AsyncSession, player_id: int, season_year: int | None = None
) -> list[PitchingStatsSeason]:
    stmt = select(PitchingStatsSeason).where(PitchingStatsSeason.player_id == player_id)
    if season_year:
        stmt = stmt.where(PitchingStatsSeason.season_year == season_year)
    stmt = stmt.order_by(PitchingStatsSeason.season_year.desc())
    result = await session.execute(stmt)
    return list(result.scalars().all())
