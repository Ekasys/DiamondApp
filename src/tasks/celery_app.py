"""Celery application factory and configuration."""

from celery import Celery
from celery.schedules import crontab

from src.config import settings

celery_app = Celery(
    "sportsapp",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "src.tasks.ingestion_tasks",
        "src.tasks.compute_tasks",
        "src.tasks.prediction_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="US/Eastern",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)

# Beat schedule
celery_app.conf.beat_schedule = {
    "fetch-game-results-daily": {
        "task": "src.tasks.ingestion_tasks.fetch_yesterday_results",
        "schedule": crontab(hour=6, minute=0),
    },
    "fetch-statcast-daily": {
        "task": "src.tasks.ingestion_tasks.fetch_yesterday_statcast",
        "schedule": crontab(hour=8, minute=0),
    },
    "recompute-season-stats": {
        "task": "src.tasks.compute_tasks.recompute_season_stats",
        "schedule": crontab(hour=10, minute=0),
    },
    "fetch-probable-pitchers": {
        "task": "src.tasks.ingestion_tasks.fetch_today_probable_pitchers",
        "schedule": crontab(hour=14, minute=0),
    },
    "generate-daily-predictions": {
        "task": "src.tasks.prediction_tasks.generate_daily_predictions",
        "schedule": crontab(hour=15, minute=0),
    },
    "compute-expected-stats": {
        "task": "src.tasks.compute_tasks.compute_expected_stats",
        "schedule": crontab(hour=11, minute=0),
    },
    "compute-team-trends": {
        "task": "src.tasks.compute_tasks.compute_team_trends",
        "schedule": crontab(hour=12, minute=0),
    },
    "generate-weekly-projections": {
        "task": "src.tasks.prediction_tasks.generate_weekly_projections",
        "schedule": crontab(hour=5, minute=0, day_of_week="monday"),
    },
    "backfill-prediction-outcomes": {
        "task": "src.tasks.prediction_tasks.backfill_prediction_outcomes",
        "schedule": crontab(hour=7, minute=0),
    },
}
