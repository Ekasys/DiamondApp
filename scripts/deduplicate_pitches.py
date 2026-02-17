"""One-time deduplication script.

Removes duplicate rows from tables that are about to receive unique
constraints.  Run this **before** the Alembic migration that adds the
constraints (003_add_unique_constraints_and_backfill_log).

Usage:
    python -m scripts.deduplicate_pitches

For every table the script:
  1. Identifies duplicate groups by the natural-key columns.
  2. Within each group keeps the row with the lowest ``id``.
  3. Deletes the remaining rows in batches of 1 000 to avoid OOM.

Tables handled
--------------
* pitches            -> (game_id, pitcher_id, batter_id, at_bat_number, pitch_number)
* batting_stats_season -> (player_id, season_year)
* pitching_stats_season -> (player_id, season_year)
* predictions        -> (game_id, model_name)
* player_projections -> (player_id, season_year, projection_date, model_name)
* team_daily_stats   -> (team_id, game_date)
"""

from __future__ import annotations

import logging
import time

from sqlalchemy import text

from src.db.engine import SyncSessionLocal

logger = logging.getLogger(__name__)

BATCH_SIZE = 1_000

# Each entry: (table_name, natural-key columns)
DEDUP_TARGETS: list[tuple[str, list[str]]] = [
    ("pitches", ["game_id", "pitcher_id", "batter_id", "at_bat_number", "pitch_number"]),
    ("batting_stats_season", ["player_id", "season_year"]),
    ("pitching_stats_season", ["player_id", "season_year"]),
    ("predictions", ["game_id", "model_name"]),
    ("player_projections", ["player_id", "season_year", "projection_date", "model_name"]),
    ("team_daily_stats", ["team_id", "game_date"]),
]


def _find_duplicate_ids(session, table: str, key_cols: list[str]) -> list[int]:
    """Return ids to DELETE (all duplicates except the lowest-id keeper).

    Uses a window function so we only need a single pass through the table:
        SELECT id FROM (
            SELECT id,
                   ROW_NUMBER() OVER (
                       PARTITION BY <key_cols> ORDER BY id
                   ) AS rn
            FROM <table>
        ) sub
        WHERE rn > 1
    """
    cols_csv = ", ".join(key_cols)
    sql = text(
        f"SELECT id FROM ("
        f"  SELECT id, ROW_NUMBER() OVER ("
        f"    PARTITION BY {cols_csv} ORDER BY id"
        f"  ) AS rn"
        f"  FROM {table}"
        f") sub "
        f"WHERE rn > 1"
    )
    rows = session.execute(sql).fetchall()
    return [row[0] for row in rows]


def _batched_delete(session, table: str, ids: list[int]) -> int:
    """Delete rows by id in batches, committing after each batch.

    Returns the total number of rows deleted.
    """
    total_deleted = 0
    for start in range(0, len(ids), BATCH_SIZE):
        batch = ids[start : start + BATCH_SIZE]
        sql = text(f"DELETE FROM {table} WHERE id = ANY(:ids)")
        result = session.execute(sql, {"ids": batch})
        session.commit()
        deleted = result.rowcount
        total_deleted += deleted
        logger.info(
            "  %s: deleted batch %d-%d (%d rows)",
            table,
            start,
            start + len(batch) - 1,
            deleted,
        )
    return total_deleted


def dedup_table(session, table: str, key_cols: list[str]) -> None:
    """Find and remove duplicates for a single table."""
    logger.info("Scanning '%s' for duplicates on (%s) ...", table, ", ".join(key_cols))
    t0 = time.perf_counter()

    ids_to_delete = _find_duplicate_ids(session, table, key_cols)

    if not ids_to_delete:
        logger.info("  '%s': no duplicates found.", table)
        return

    logger.info("  '%s': %d duplicate rows found. Deleting ...", table, len(ids_to_delete))
    total = _batched_delete(session, table, ids_to_delete)
    elapsed = time.perf_counter() - t0
    logger.info(
        "  '%s': finished -- %d rows deleted in %.1f s.",
        table,
        total,
        elapsed,
    )


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    logger.info("=== Starting deduplication run ===")
    t_start = time.perf_counter()

    session = SyncSessionLocal()
    try:
        for table, key_cols in DEDUP_TARGETS:
            dedup_table(session, table, key_cols)
    finally:
        session.close()

    elapsed = time.perf_counter() - t_start
    logger.info("=== Deduplication complete in %.1f s ===", elapsed)


if __name__ == "__main__":
    main()
