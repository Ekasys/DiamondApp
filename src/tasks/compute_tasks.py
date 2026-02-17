"""Celery tasks for stat computation."""

import logging
from datetime import date

from src.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    name="src.tasks.compute_tasks.recompute_season_stats",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=600,
    max_retries=3,
)
def recompute_season_stats(self):
    """Recompute season-level stats from the latest data."""
    from src.ingestion.fangraphs import (
        fetch_and_store_batting_stats,
        fetch_and_store_pitching_stats,
    )

    current_year = date.today().year
    batting = fetch_and_store_batting_stats(current_year)
    pitching = fetch_and_store_pitching_stats(current_year)
    logger.info(
        "Recomputed season stats for %d: %d batting, %d pitching",
        current_year,
        batting,
        pitching,
    )
    return {"batting": batting, "pitching": pitching}


@celery_app.task(
    name="src.tasks.compute_tasks.compute_expected_stats",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=600,
    max_retries=3,
)
def compute_expected_stats(self):
    """Compute xBA, xwOBA, xERA from Statcast pitch data."""
    from src.analytics.expected_stats import ExpectedStatsCalculator
    from src.db.engine import SyncSessionLocal

    current_year = date.today().year
    with SyncSessionLocal() as session:
        calc = ExpectedStatsCalculator(session)
        batting_updated = calc.update_season_batting_xstats(current_year)
        pitching_updated = calc.update_season_pitching_xstats(current_year)

    logger.info(
        "Computed expected stats for %d: %d batters, %d pitchers",
        current_year,
        batting_updated,
        pitching_updated,
    )
    return {"batting_updated": batting_updated, "pitching_updated": pitching_updated}


@celery_app.task(
    name="src.tasks.compute_tasks.compute_team_trends",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=600,
    max_retries=3,
)
def compute_team_trends(self):
    """Compute daily team trend snapshots."""
    from src.analytics.trends import TeamTrendCalculator
    from src.db.engine import SyncSessionLocal

    today = date.today()
    with SyncSessionLocal() as session:
        calc = TeamTrendCalculator(session)
        teams_updated = calc.update_all_teams(today)

    logger.info("Computed team trends for %s: %d teams", today, teams_updated)
    return {"teams_updated": teams_updated, "date": str(today)}
