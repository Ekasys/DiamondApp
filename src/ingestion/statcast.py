"""Fetch Statcast pitch-level data via pybaseball."""

import logging
from datetime import date, timedelta

import pandas as pd
from pybaseball import statcast

from src.config import settings
from src.db.engine import SyncSessionLocal
from src.db.models.game import Game
from src.db.models.pitch import Pitch
from src.db.models.player import Player

logger = logging.getLogger(__name__)


def fetch_statcast_chunk(start_dt: date, end_dt: date) -> pd.DataFrame:
    """Fetch Statcast data for a date range. Returns a DataFrame."""
    logger.info("Fetching Statcast data from %s to %s", start_dt, end_dt)
    df = statcast(
        start_dt=start_dt.strftime("%Y-%m-%d"),
        end_dt=end_dt.strftime("%Y-%m-%d"),
    )
    if df is None or df.empty:
        logger.warning("No Statcast data returned for %s to %s", start_dt, end_dt)
        return pd.DataFrame()
    return df


def store_statcast_data(df: pd.DataFrame) -> int:
    """Store a Statcast DataFrame into the pitches table. Returns row count.

    Performs deduplication by querying existing pitch keys for the game_ids
    present in the chunk before inserting. Rows whose
    (game_id, pitcher_id, batter_id, at_bat_number, pitch_number) already
    exist in the database are skipped.
    """
    if df.empty:
        return 0

    count = 0
    skipped = 0

    with SyncSessionLocal() as session:
        # Build lookup caches for players and games
        player_cache: dict[int, int] = {}  # mlb_id -> db id
        game_cache: dict[int, int] = {}  # game_pk -> db id

        # ------------------------------------------------------------------
        # Pre-load existing pitch keys for this chunk's game_ids so we can
        # skip duplicates without hitting a UniqueConstraint error.
        # ------------------------------------------------------------------
        raw_game_pks = df["game_pk"].dropna().unique()
        chunk_game_pks = [int(gp) for gp in raw_game_pks]

        # Map game_pk -> db game id for every game_pk in this chunk
        if chunk_game_pks:
            games_in_db = (
                session.query(Game.mlb_game_pk, Game.id)
                .filter(Game.mlb_game_pk.in_(chunk_game_pks))
                .all()
            )
            for mlb_pk, db_id in games_in_db:
                game_cache[mlb_pk] = db_id

        # Collect the set of db game_ids we actually found
        db_game_ids = list(game_cache.values())

        existing_keys: set[tuple[int, int, int, int, int]] = set()
        if db_game_ids:
            rows = (
                session.query(
                    Pitch.game_id,
                    Pitch.pitcher_id,
                    Pitch.batter_id,
                    Pitch.at_bat_number,
                    Pitch.pitch_number,
                )
                .filter(Pitch.game_id.in_(db_game_ids))
                .all()
            )
            existing_keys = {(r[0], r[1], r[2], r[3], r[4]) for r in rows}

        if existing_keys:
            logger.info(
                "Found %d existing pitch keys for deduplication", len(existing_keys)
            )

        # ------------------------------------------------------------------
        # Iterate rows and insert, skipping duplicates
        # ------------------------------------------------------------------
        for _, row in df.iterrows():
            pitcher_mlb_id = row.get("pitcher")
            batter_mlb_id = row.get("batter")
            game_pk = row.get("game_pk")

            if pd.isna(pitcher_mlb_id) or pd.isna(batter_mlb_id) or pd.isna(game_pk):
                continue

            pitcher_mlb_id = int(pitcher_mlb_id)
            batter_mlb_id = int(batter_mlb_id)
            game_pk = int(game_pk)

            # Resolve pitcher DB id
            if pitcher_mlb_id not in player_cache:
                p = session.query(Player).filter_by(mlb_id=pitcher_mlb_id).first()
                if p:
                    player_cache[pitcher_mlb_id] = p.id
                else:
                    continue
            pitcher_db_id = player_cache[pitcher_mlb_id]

            # Resolve batter DB id
            if batter_mlb_id not in player_cache:
                b = session.query(Player).filter_by(mlb_id=batter_mlb_id).first()
                if b:
                    player_cache[batter_mlb_id] = b.id
                else:
                    continue
            batter_db_id = player_cache[batter_mlb_id]

            # Resolve game DB id
            if game_pk not in game_cache:
                g = session.query(Game).filter_by(mlb_game_pk=game_pk).first()
                if g:
                    game_cache[game_pk] = g.id
                else:
                    continue
            game_db_id = game_cache[game_pk]

            at_bat_num = (
                int(row.get("at_bat_number", 0))
                if not pd.isna(row.get("at_bat_number"))
                else 0
            )
            pitch_num = (
                int(row.get("pitch_number", 0))
                if not pd.isna(row.get("pitch_number"))
                else 0
            )

            # Dedup check
            pitch_key = (game_db_id, pitcher_db_id, batter_db_id, at_bat_num, pitch_num)
            if pitch_key in existing_keys:
                skipped += 1
                continue

            game_date_val = pd.to_datetime(row.get("game_date")).date()

            pitch = Pitch(
                game_id=game_db_id,
                pitcher_id=pitcher_db_id,
                batter_id=batter_db_id,
                inning=int(row.get("inning", 0)) if not pd.isna(row.get("inning")) else 0,
                top_bottom="Top" if row.get("inning_topbot") == "Top" else "Bot",
                at_bat_number=at_bat_num,
                pitch_number=pitch_num,
                pitch_type=row.get("pitch_type") if not pd.isna(row.get("pitch_type")) else None,
                release_speed=_safe_float(row, "release_speed"),
                release_spin_rate=_safe_float(row, "release_spin_rate"),
                pfx_x=_safe_float(row, "pfx_x"),
                pfx_z=_safe_float(row, "pfx_z"),
                plate_x=_safe_float(row, "plate_x"),
                plate_z=_safe_float(row, "plate_z"),
                launch_speed=_safe_float(row, "launch_speed"),
                launch_angle=_safe_float(row, "launch_angle"),
                hit_distance=_safe_float(row, "hit_distance_sc"),
                events=row.get("events") if not pd.isna(row.get("events")) else None,
                description=row.get("description")
                if not pd.isna(row.get("description"))
                else None,
                zone=int(row.get("zone")) if not pd.isna(row.get("zone")) else None,
                stand=row.get("stand") if not pd.isna(row.get("stand")) else None,
                p_throws=row.get("p_throws") if not pd.isna(row.get("p_throws")) else None,
                estimated_ba=_safe_float(row, "estimated_ba_using_speedangle"),
                estimated_woba=_safe_float(row, "estimated_woba_using_speedangle"),
                woba_value=_safe_float(row, "woba_value"),
                woba_denom=int(row.get("woba_denom"))
                if not pd.isna(row.get("woba_denom"))
                else None,
                game_date=game_date_val,
                season_year=game_date_val.year,
                is_barrel=bool(row.get("barrel")) if not pd.isna(row.get("barrel")) else None,
            )
            session.add(pitch)
            existing_keys.add(pitch_key)
            count += 1

            # Flush in batches to avoid OOM
            if count % 5000 == 0:
                session.flush()
                logger.info("Flushed %d pitches", count)

        session.commit()

    logger.info("Inserted %d pitches, skipped %d duplicates", count, skipped)
    return count


def fetch_and_store_statcast_range(
    start_date: date, end_date: date
) -> dict[str, int | list[tuple[date, date]]]:
    """Fetch and store Statcast data in chunks to respect rate limits.

    Returns a dict with ``total_stored`` (int) and ``failed_ranges``
    (list of (start, end) date tuples for chunks that raised exceptions).
    """
    chunk_days = settings.statcast_chunk_days
    total = 0
    failed_ranges: list[tuple[date, date]] = []
    current = start_date

    while current <= end_date:
        chunk_end = min(current + timedelta(days=chunk_days - 1), end_date)
        try:
            df = fetch_statcast_chunk(current, chunk_end)
            stored = store_statcast_data(df)
            total += stored
            logger.info(
                "Stored %d pitches for %s to %s (total: %d)",
                stored,
                current,
                chunk_end,
                total,
            )
        except Exception:
            logger.warning(
                "Failed to fetch/store Statcast chunk %s to %s",
                current,
                chunk_end,
                exc_info=True,
            )
            failed_ranges.append((current, chunk_end))
        current = chunk_end + timedelta(days=1)

    if failed_ranges:
        logger.warning(
            "%d Statcast chunk(s) failed: %s",
            len(failed_ranges),
            failed_ranges,
        )

    return {"total_stored": total, "failed_ranges": failed_ranges}


def _safe_float(row: pd.Series, key: str) -> float | None:
    val = row.get(key)
    if pd.isna(val):
        return None
    return float(val)
