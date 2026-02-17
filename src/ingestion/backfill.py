"""Resumable historical data backfill script.

Tracks each step in the ``backfill_log`` table so that re-running skips
already-completed work. Pass ``force=True`` to re-run completed steps,
or ``only_step`` to execute a single named step.
"""

import logging
import traceback
from datetime import date, datetime, timedelta, timezone
from calendar import monthrange

from src.db.engine import SyncSessionLocal
from src.db.models.backfill_log import BackfillLog
from src.db.models.team import Team

logger = logging.getLogger(__name__)

# Months that span a typical MLB season (March through November)
_SEASON_MONTHS = [3, 4, 5, 6, 7, 8, 9, 10, 11]


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

def _log_step(
    session,
    step_name: str,
    status: str,
    rows_affected: int | None = None,
    error_message: str | None = None,
) -> None:
    """Upsert a BackfillLog entry for *step_name*.

    * ``"started"``  -- sets ``started_at`` to now.
    * ``"completed"`` / ``"failed"`` -- sets ``completed_at`` to now.
    """
    now = datetime.now(timezone.utc)
    entry = session.query(BackfillLog).filter_by(step_name=step_name).first()

    if entry is None:
        entry = BackfillLog(
            step_name=step_name,
            status=status,
            rows_affected=rows_affected,
            error_message=error_message,
            started_at=now,
            completed_at=now if status in ("completed", "failed") else None,
        )
        session.add(entry)
    else:
        entry.status = status
        if rows_affected is not None:
            entry.rows_affected = rows_affected
        if error_message is not None:
            entry.error_message = error_message
        if status == "started":
            entry.started_at = now
            entry.completed_at = None
        elif status in ("completed", "failed"):
            entry.completed_at = now

    session.commit()


def _is_step_completed(session, step_name: str) -> bool:
    """Return ``True`` if *step_name* has already completed successfully."""
    entry = session.query(BackfillLog).filter_by(step_name=step_name).first()
    return entry is not None and entry.status == "completed"


def print_backfill_status() -> None:
    """Print a formatted table of all BackfillLog entries."""
    with SyncSessionLocal() as session:
        entries = (
            session.query(BackfillLog)
            .order_by(BackfillLog.started_at)
            .all()
        )

    if not entries:
        print("No backfill log entries found.")
        return

    header = f"{'Step Name':<40} {'Status':<12} {'Rows':<10} {'Started':<22} {'Completed':<22}"
    print(header)
    print("-" * len(header))
    for e in entries:
        rows_str = str(e.rows_affected) if e.rows_affected is not None else "-"
        started_str = e.started_at.strftime("%Y-%m-%d %H:%M:%S") if e.started_at else "-"
        completed_str = e.completed_at.strftime("%Y-%m-%d %H:%M:%S") if e.completed_at else "-"
        print(f"{e.step_name:<40} {e.status:<12} {rows_str:<10} {started_str:<22} {completed_str:<22}")


# ---------------------------------------------------------------------------
# Main backfill orchestrator
# ---------------------------------------------------------------------------

def backfill_all(
    start_year: int = 2023,
    end_year: int = 2026,
    force: bool = False,
    only_step: str | None = None,
) -> None:
    """Run full historical backfill with smart resume.

    Pipeline order:
        1. Teams
        2. Players (rosters for all active teams)
        3. Per year (start_year .. end_year):
            a. Games -- chunked by month
            b. Batting stats
            c. Pitching stats
            d. Statcast -- 7-day chunks handled internally

    Parameters
    ----------
    start_year : int
        First season to backfill (inclusive).
    end_year : int
        Last season to backfill (inclusive). If this equals the current
        calendar year, the season end date is capped at today.
    force : bool
        When ``True``, re-run steps even if they are already marked
        completed (the old log entry is deleted first).
    only_step : str | None
        If provided, only execute the step whose ``step_name`` matches
        this value exactly. All other steps are skipped.
    """
    # Lazy imports — these pull in pybaseball, statsapi, etc. which may
    # not be installed when the module is imported just for ``print_backfill_status``.
    from src.ingestion.fangraphs import fetch_and_store_batting_stats, fetch_and_store_pitching_stats
    from src.ingestion.mlb_api import fetch_and_store_games, fetch_and_store_players, fetch_and_store_teams
    from src.ingestion.statcast import fetch_and_store_statcast_range

    errors: list[str] = []

    def _should_run(step_name: str) -> bool:
        """Decide whether *step_name* should execute."""
        if only_step is not None and step_name != only_step:
            return False
        with SyncSessionLocal() as session:
            if force:
                existing = session.query(BackfillLog).filter_by(step_name=step_name).first()
                if existing:
                    session.delete(existing)
                    session.commit()
                return True
            if _is_step_completed(session, step_name):
                logger.info("Skipping already-completed step: %s", step_name)
                return False
        return True

    def _mark_started(step_name: str) -> None:
        with SyncSessionLocal() as session:
            _log_step(session, step_name, "started")

    def _mark_completed(step_name: str, rows: int | None = None) -> None:
        with SyncSessionLocal() as session:
            _log_step(session, step_name, "completed", rows_affected=rows)

    def _mark_failed(step_name: str, error: str) -> None:
        with SyncSessionLocal() as session:
            _log_step(session, step_name, "failed", error_message=error)

    # ------------------------------------------------------------------
    # Step 1: Teams
    # ------------------------------------------------------------------
    step = "teams"
    if _should_run(step):
        logger.info("=== Backfilling teams ===")
        _mark_started(step)
        try:
            team_count = fetch_and_store_teams()
            logger.info("Stored %d teams", team_count)
            _mark_completed(step, rows=team_count)
        except Exception as e:
            msg = f"FAILED to backfill teams: {e}"
            logger.error(msg)
            logger.error(traceback.format_exc())
            errors.append(msg)
            _mark_failed(step, str(e))

    # ------------------------------------------------------------------
    # Step 2: Players
    # ------------------------------------------------------------------
    step = "players"
    if _should_run(step):
        logger.info("=== Backfilling players ===")
        _mark_started(step)
        try:
            with SyncSessionLocal() as session:
                teams = session.query(Team).filter_by(is_active=True).all()
                team_mlb_ids = [t.mlb_id for t in teams]

            total_players = 0
            for mlb_id in team_mlb_ids:
                try:
                    count = fetch_and_store_players(mlb_id)
                    total_players += count
                except Exception as e:
                    msg = f"FAILED to fetch roster for team mlb_id={mlb_id}: {e}"
                    logger.error(msg)
                    errors.append(msg)

            logger.info("Stored %d players across %d teams", total_players, len(team_mlb_ids))
            _mark_completed(step, rows=total_players)
        except Exception as e:
            msg = f"FAILED to backfill players: {e}"
            logger.error(msg)
            logger.error(traceback.format_exc())
            errors.append(msg)
            _mark_failed(step, str(e))

    # ------------------------------------------------------------------
    # Per-year steps
    # ------------------------------------------------------------------
    today = date.today()

    for year in range(start_year, end_year + 1):
        logger.info("=== Backfilling season %d ===", year)

        season_start = date(year, 3, 20)
        if year == today.year:
            season_end = min(today, date(year, 11, 5))
        else:
            season_end = date(year, 11, 5)

        # --- 3a. Games (chunked by month) ---
        for month in _SEASON_MONTHS:
            step = f"games:{year}:{month:02d}"
            if not _should_run(step):
                continue

            month_start = date(year, month, 1)
            _, last_day = monthrange(year, month)
            month_end = date(year, month, last_day)

            # Clamp to the actual season window
            chunk_start = max(month_start, season_start)
            chunk_end = min(month_end, season_end)

            if chunk_start > chunk_end:
                # This month is entirely outside the season window
                continue

            logger.info("Fetching games for %d-%02d (%s to %s)", year, month, chunk_start, chunk_end)
            _mark_started(step)
            try:
                game_count = fetch_and_store_games(chunk_start, chunk_end)
                logger.info("Stored %d games for %d-%02d", game_count, year, month)
                _mark_completed(step, rows=game_count)
            except Exception as e:
                msg = f"FAILED to fetch games for {year}-{month:02d}: {e}"
                logger.error(msg)
                logger.error(traceback.format_exc())
                errors.append(msg)
                _mark_failed(step, str(e))

        # --- 3b. Batting stats ---
        step = f"batting:{year}"
        if _should_run(step):
            _mark_started(step)
            try:
                batting_count = fetch_and_store_batting_stats(year)
                logger.info("Stored %d batting stat records for %d", batting_count, year)
                _mark_completed(step, rows=batting_count)
            except Exception as e:
                msg = f"FAILED to fetch batting stats for {year}: {e}"
                logger.error(msg)
                logger.error(traceback.format_exc())
                errors.append(msg)
                _mark_failed(step, str(e))

        # --- 3c. Pitching stats ---
        step = f"pitching:{year}"
        if _should_run(step):
            _mark_started(step)
            try:
                pitching_count = fetch_and_store_pitching_stats(year)
                logger.info("Stored %d pitching stat records for %d", pitching_count, year)
                _mark_completed(step, rows=pitching_count)
            except Exception as e:
                msg = f"FAILED to fetch pitching stats for {year}: {e}"
                logger.error(msg)
                logger.error(traceback.format_exc())
                errors.append(msg)
                _mark_failed(step, str(e))

        # --- 3d. Expected stats (xBA, xwOBA from Statcast pitch data) ---
        step = f"expected_stats:{year}"
        if _should_run(step):
            _mark_started(step)
            try:
                from src.analytics.expected_stats import ExpectedStatsCalculator

                with SyncSessionLocal() as session:
                    calc = ExpectedStatsCalculator(session)
                    bat_updated = calc.update_season_batting_xstats(year)
                    pit_updated = calc.update_season_pitching_xstats(year)
                logger.info(
                    "Computed expected stats for %d: %d batters, %d pitchers",
                    year, bat_updated, pit_updated,
                )
                _mark_completed(step, rows=bat_updated + pit_updated)
            except Exception as e:
                msg = f"FAILED to compute expected stats for {year}: {e}"
                logger.error(msg)
                logger.error(traceback.format_exc())
                errors.append(msg)
                _mark_failed(step, str(e))

        # --- 3e. Statcast (7-day chunks, error handling is internal) ---
        # Build 7-day windows and create a step per window
        current = season_start
        while current <= season_end:
            chunk_end = min(current + timedelta(days=6), season_end)
            step = f"statcast:{year}:{current.strftime('%m-%d')}_{chunk_end.strftime('%m-%d')}"

            if _should_run(step):
                logger.info(
                    "Fetching Statcast data for %s to %s ...", current, chunk_end
                )
                _mark_started(step)
                try:
                    result = fetch_and_store_statcast_range(current, chunk_end)
                    total_stored = result["total_stored"]
                    failed = result["failed_ranges"]

                    if failed:
                        msg = (
                            f"Statcast {step}: stored {total_stored} pitches "
                            f"but {len(failed)} sub-chunk(s) failed: {failed}"
                        )
                        logger.warning(msg)
                        errors.append(msg)
                        _mark_failed(step, msg)
                    else:
                        logger.info("Stored %d pitches for %s", total_stored, step)
                        _mark_completed(step, rows=total_stored)
                except Exception as e:
                    msg = f"FAILED Statcast step {step}: {e}"
                    logger.error(msg)
                    logger.error(traceback.format_exc())
                    errors.append(msg)
                    _mark_failed(step, str(e))

            current = chunk_end + timedelta(days=1)

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    logger.info("=== Backfill complete ===")
    if errors:
        logger.warning("=== %d ERRORS occurred during backfill ===", len(errors))
        for i, err in enumerate(errors, 1):
            logger.warning("  %d. %s", i, err)
    else:
        logger.info("All steps completed successfully!")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    backfill_all()
