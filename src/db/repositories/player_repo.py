from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.db.models.player import Player
from src.db.models.stats import BattingStatsSeason, PitchingStatsSeason


async def get_player_by_id(session: AsyncSession, player_id: int) -> Player | None:
    stmt = (
        select(Player)
        .options(
            selectinload(Player.batting_stats),
            selectinload(Player.pitching_stats),
            selectinload(Player.projections),
        )
        .where(Player.id == player_id)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_players_by_team(session: AsyncSession, team_id: int) -> list[Player]:
    stmt = (
        select(Player)
        .where(Player.team_id == team_id, Player.is_active == True)
        .order_by(Player.full_name)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def search_players(session: AsyncSession, query: str, limit: int = 20) -> list[Player]:
    stmt = (
        select(Player)
        .where(Player.full_name.ilike(f"%{query}%"))
        .order_by(Player.full_name)
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_batting_leaders(
    session: AsyncSession, season_year: int, stat: str = "war", limit: int = 25
) -> list[BattingStatsSeason]:
    column = getattr(BattingStatsSeason, stat, BattingStatsSeason.war)
    stmt = (
        select(BattingStatsSeason)
        .options(selectinload(BattingStatsSeason.player))
        .where(
            BattingStatsSeason.season_year == season_year,
            BattingStatsSeason.pa >= 100,
        )
        .order_by(column.desc().nulls_last())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_pitching_leaders(
    session: AsyncSession, season_year: int, stat: str = "war", limit: int = 25
) -> list[PitchingStatsSeason]:
    column = getattr(PitchingStatsSeason, stat, PitchingStatsSeason.war)
    stmt = (
        select(PitchingStatsSeason)
        .options(selectinload(PitchingStatsSeason.player))
        .where(
            PitchingStatsSeason.season_year == season_year,
            PitchingStatsSeason.ip >= 20,
        )
        .order_by(column.desc().nulls_last())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())
