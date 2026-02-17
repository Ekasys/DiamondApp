from sqlalchemy.ext.asyncio import AsyncSession

from src.db.repositories import player_repo
from src.schemas.player import (
    BattingStatsResponse,
    PitchingStatsResponse,
    PlayerDetailResponse,
    PlayerResponse,
)


async def get_player_detail(session: AsyncSession, player_id: int) -> PlayerDetailResponse | None:
    player = await player_repo.get_player_by_id(session, player_id)
    if not player:
        return None

    batting = [BattingStatsResponse.model_validate(s) for s in player.batting_stats]
    pitching = [PitchingStatsResponse.model_validate(s) for s in player.pitching_stats]

    return PlayerDetailResponse(
        id=player.id,
        mlb_id=player.mlb_id,
        full_name=player.full_name,
        position=player.position,
        bats=player.bats,
        throws=player.throws,
        birth_date=player.birth_date,
        team_id=player.team_id,
        is_active=player.is_active,
        batting_stats=batting,
        pitching_stats=pitching,
    )


async def search_players(
    session: AsyncSession, query: str, limit: int = 20
) -> list[PlayerResponse]:
    players = await player_repo.search_players(session, query, limit)
    return [PlayerResponse.model_validate(p) for p in players]


async def get_players_by_team(
    session: AsyncSession, team_id: int
) -> list[PlayerResponse]:
    """Get all active players on a team."""
    players = await player_repo.get_players_by_team(session, team_id)
    return [PlayerResponse.model_validate(p) for p in players]


async def get_batting_leaders(session: AsyncSession, season_year: int, stat: str = "war", limit: int = 25):
    """Return batting stat leaders as ORM objects with .player eagerly loaded."""
    return await player_repo.get_batting_leaders(session, season_year, stat, limit)


async def get_pitching_leaders(session: AsyncSession, season_year: int, stat: str = "war", limit: int = 25):
    """Return pitching stat leaders as ORM objects with .player eagerly loaded."""
    return await player_repo.get_pitching_leaders(session, season_year, stat, limit)
