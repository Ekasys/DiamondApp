"""Celery tasks for data ingestion."""

import logging
from datetime import date, timedelta

from src.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    name="src.tasks.ingestion_tasks.fetch_yesterday_results",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=600,
    max_retries=3,
)
def fetch_yesterday_results(self):
    """Fetch game results from yesterday."""
    from src.ingestion.mlb_api import fetch_and_store_games

    yesterday = date.today() - timedelta(days=1)
    count = fetch_and_store_games(yesterday, yesterday)
    logger.info("Fetched %d game results for %s", count, yesterday)
    return count


@celery_app.task(
    name="src.tasks.ingestion_tasks.fetch_yesterday_statcast",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=600,
    max_retries=3,
)
def fetch_yesterday_statcast(self):
    """Fetch Statcast pitch data from yesterday."""
    from src.db.engine import SyncSessionLocal
    from src.db.models.pitch import Pitch
    from src.ingestion.statcast import fetch_and_store_statcast_range

    yesterday = date.today() - timedelta(days=1)

    # Check if we already have pitches for yesterday
    with SyncSessionLocal() as session:
        existing = session.query(Pitch).filter(Pitch.game_date == yesterday).count()
        if existing > 0:
            logger.info("Already have %d pitches for %s, skipping", existing, yesterday)
            return {"status": "already_ingested", "existing_count": existing}

    count = fetch_and_store_statcast_range(yesterday, yesterday)
    logger.info("Fetched %d pitches for %s", count, yesterday)
    return count


@celery_app.task(
    name="src.tasks.ingestion_tasks.fetch_today_probable_pitchers",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=60,
    retry_backoff_max=600,
    max_retries=3,
)
def fetch_today_probable_pitchers(self):
    """Fetch probable pitchers for today's games."""
    from src.ingestion.mlb_api import fetch_probable_pitchers

    today = date.today()
    pitchers = fetch_probable_pitchers(today)
    logger.info("Fetched probable pitchers for %d games on %s", len(pitchers), today)
    return len(pitchers)
