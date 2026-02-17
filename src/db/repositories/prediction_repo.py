from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.db.models.prediction import PlayerProjection, Prediction


async def get_predictions_by_date(
    session: AsyncSession, game_date: date
) -> list[Prediction]:
    from src.db.models.game import Game

    stmt = (
        select(Prediction)
        .join(Prediction.game)
        .options(selectinload(Prediction.game))
        .where(Game.game_date == game_date)
        .order_by(Prediction.predicted_at.desc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_predictions_for_game(
    session: AsyncSession, game_id: int
) -> list[Prediction]:
    stmt = (
        select(Prediction)
        .where(Prediction.game_id == game_id)
        .order_by(Prediction.predicted_at.desc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_player_projections(
    session: AsyncSession, player_id: int, season_year: int | None = None
) -> list[PlayerProjection]:
    stmt = select(PlayerProjection).where(PlayerProjection.player_id == player_id)
    if season_year:
        stmt = stmt.where(PlayerProjection.season_year == season_year)
    stmt = stmt.order_by(PlayerProjection.projection_date.desc())
    result = await session.execute(stmt)
    return list(result.scalars().all())
