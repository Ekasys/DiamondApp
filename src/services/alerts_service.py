"""Regression alerts service layer."""

import asyncio
from functools import partial

from sqlalchemy.ext.asyncio import AsyncSession

from src.analytics.regression_alerts import RegressionAlertEngine
from src.db.engine import SyncSessionLocal
from src.services.cache import CacheTTL, cached


def _run_sync(func, *args, **kwargs):
    with SyncSessionLocal() as session:
        return func(session, *args, **kwargs)


def _alert_to_dict(alert) -> dict:
    return {
        "player_id": alert.player_id,
        "player_name": alert.player_name,
        "position": alert.position,
        "team_name": alert.team_name,
        "category": alert.category.value,
        "severity": alert.severity.value,
        "direction": alert.direction.value,
        "actual_value": alert.actual_value,
        "expected_value": alert.expected_value,
        "delta": alert.delta,
        "pa_or_ip": alert.pa_or_ip,
        "message": alert.message,
        "generated_at": alert.generated_at.isoformat(),
    }


@cached("regression_alerts", ttl=CacheTTL.REGRESSION_ALERTS)
async def get_alerts(
    db: AsyncSession,
    season_year: int,
    min_batter_pa: int = 100,
    min_pitcher_ip: float = 30.0,
    severity_filter: str | None = None,
    category_filter: str | None = None,
) -> dict:
    loop = asyncio.get_event_loop()

    def _compute(session, sy, mbp, mpi):
        engine = RegressionAlertEngine(session)
        return engine.generate_all_alerts(sy, mbp, mpi)

    alerts = await loop.run_in_executor(
        None, partial(_run_sync, _compute, season_year, min_batter_pa, min_pitcher_ip)
    )

    alert_dicts = [_alert_to_dict(a) for a in alerts]

    # Apply optional filters
    if severity_filter:
        alert_dicts = [a for a in alert_dicts if a["severity"] == severity_filter]
    if category_filter:
        alert_dicts = [a for a in alert_dicts if a["category"] == category_filter]

    return {
        "season_year": season_year,
        "total_alerts": len(alert_dicts),
        "critical_count": sum(1 for a in alert_dicts if a["severity"] == "critical"),
        "high_count": sum(1 for a in alert_dicts if a["severity"] == "high"),
        "medium_count": sum(1 for a in alert_dicts if a["severity"] == "medium"),
        "low_count": sum(1 for a in alert_dicts if a["severity"] == "low"),
        "alerts": alert_dicts,
    }


@cached("player_alerts", ttl=CacheTTL.REGRESSION_ALERTS)
async def get_player_alerts(
    db: AsyncSession,
    player_id: int,
    season_year: int,
) -> dict:
    loop = asyncio.get_event_loop()

    def _compute(session, pid, sy):
        engine = RegressionAlertEngine(session)
        return engine.generate_alerts_for_player(pid, sy)

    alerts = await loop.run_in_executor(
        None, partial(_run_sync, _compute, player_id, season_year)
    )

    alert_dicts = [_alert_to_dict(a) for a in alerts]

    return {
        "season_year": season_year,
        "total_alerts": len(alert_dicts),
        "critical_count": sum(1 for a in alert_dicts if a["severity"] == "critical"),
        "high_count": sum(1 for a in alert_dicts if a["severity"] == "high"),
        "medium_count": sum(1 for a in alert_dicts if a["severity"] == "medium"),
        "low_count": sum(1 for a in alert_dicts if a["severity"] == "low"),
        "alerts": alert_dicts,
    }
