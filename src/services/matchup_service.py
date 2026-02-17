"""Matchup analysis service layer."""

import asyncio
from functools import partial

from sqlalchemy.ext.asyncio import AsyncSession

from src.analytics.matchups import MatchupAnalyzer
from src.db.engine import SyncSessionLocal
from src.services.cache import CacheTTL, cached


def _run_sync(func, *args, **kwargs):
    with SyncSessionLocal() as session:
        return func(session, *args, **kwargs)


@cached("matchup", ttl=CacheTTL.MATCHUPS)
async def get_matchup(
    db: AsyncSession,
    pitcher_id: int,
    batter_id: int,
    season_year: int,
) -> dict | None:
    loop = asyncio.get_event_loop()

    def _compute(session, pid, bid, sy):
        analyzer = MatchupAnalyzer(session)
        result = analyzer.get_matchup(pid, bid, sy)
        if result is None:
            return None
        return result.__dict__

    return await loop.run_in_executor(
        None, partial(_run_sync, _compute, pitcher_id, batter_id, season_year)
    )


@cached("matchup_summary", ttl=CacheTTL.MATCHUPS)
async def get_pitcher_summary(
    db: AsyncSession,
    pitcher_id: int,
    season_year: int,
    min_pa: int = 5,
) -> dict | None:
    loop = asyncio.get_event_loop()

    def _compute(session, pid, sy, mp):
        analyzer = MatchupAnalyzer(session)
        return analyzer.get_pitcher_matchup_summary(pid, sy, mp)

    result = await loop.run_in_executor(
        None, partial(_run_sync, _compute, pitcher_id, season_year, min_pa)
    )
    if not result or result["total_matchups"] == 0:
        return None
    return result
