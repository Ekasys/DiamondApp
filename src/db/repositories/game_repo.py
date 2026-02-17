from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.db.models.game import Game
from src.db.models.team import Team


async def get_games_by_date(session: AsyncSession, game_date: date) -> list[Game]:
    stmt = (
        select(Game)
        .options(selectinload(Game.home_team), selectinload(Game.away_team))
        .where(Game.game_date == game_date)
        .order_by(Game.mlb_game_pk)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_game_by_id(session: AsyncSession, game_id: int) -> Game | None:
    stmt = (
        select(Game)
        .options(
            selectinload(Game.home_team),
            selectinload(Game.away_team),
            selectinload(Game.home_starter),
            selectinload(Game.away_starter),
            selectinload(Game.predictions),
        )
        .where(Game.id == game_id)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_recent_games(
    session: AsyncSession, team_id: int, limit: int = 10
) -> list[Game]:
    stmt = (
        select(Game)
        .where((Game.home_team_id == team_id) | (Game.away_team_id == team_id))
        .where(Game.status == "final")
        .order_by(Game.game_date.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_team_schedule(
    session: AsyncSession, team_id: int, start_date: date, end_date: date
) -> list[Game]:
    """Get games for a team within a date range."""
    stmt = (
        select(Game)
        .options(
            selectinload(Game.home_team),
            selectinload(Game.away_team),
            selectinload(Game.home_starter),
            selectinload(Game.away_starter),
        )
        .where(
            (Game.home_team_id == team_id) | (Game.away_team_id == team_id),
            Game.game_date >= start_date,
            Game.game_date <= end_date,
        )
        .order_by(Game.game_date)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_weekly_schedule(
    session: AsyncSession, start_date: date, end_date: date
) -> list[Game]:
    """Get all games in a date range."""
    stmt = (
        select(Game)
        .options(
            selectinload(Game.home_team),
            selectinload(Game.away_team),
        )
        .where(
            Game.game_date >= start_date,
            Game.game_date <= end_date,
        )
        .order_by(Game.game_date, Game.mlb_game_pk)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())
