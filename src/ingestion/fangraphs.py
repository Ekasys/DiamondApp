"""Fetch season-level stats from FanGraphs via pybaseball."""

import logging
from datetime import datetime, timezone

import pandas as pd
from pybaseball import batting_stats, pitching_stats

from src.db.engine import SyncSessionLocal
from src.db.models.player import Player
from src.db.models.stats import BattingStatsSeason, PitchingStatsSeason

logger = logging.getLogger(__name__)


def fetch_and_store_batting_stats(season: int) -> int:
    """Fetch FanGraphs batting stats for a season and store. Returns count."""
    logger.info("Fetching batting stats for %d", season)
    try:
        df = batting_stats(season, qual=0)
    except Exception as e:
        logger.error("pybaseball batting_stats(%d) failed: %s", season, e)
        raise

    if df is None or df.empty:
        logger.warning("No batting stats returned for %d", season)
        return 0

    logger.info("Got %d batting rows from FanGraphs for %d", len(df), season)

    count = 0
    skipped = 0
    now = datetime.now(timezone.utc)
    with SyncSessionLocal() as session:
        for _, row in df.iterrows():
            try:
                name = str(row.get("Name", "")).strip()
                if not name:
                    skipped += 1
                    continue

                player = session.query(Player).filter(Player.full_name == name).first()
                if not player:
                    skipped += 1
                    continue

                existing = (
                    session.query(BattingStatsSeason)
                    .filter_by(player_id=player.id, season_year=season)
                    .first()
                )

                stats_data = dict(
                    games=_safe_int(row, "G"),
                    pa=_safe_int(row, "PA"),
                    ab=_safe_int(row, "AB"),
                    hits=_safe_int(row, "H"),
                    doubles=_safe_int(row, "2B"),
                    triples=_safe_int(row, "3B"),
                    hr=_safe_int(row, "HR"),
                    rbi=_safe_int(row, "RBI"),
                    bb=_safe_int(row, "BB"),
                    so=_safe_int(row, "SO"),
                    sb=_safe_int(row, "SB"),
                    avg=_safe_float(row, "AVG"),
                    obp=_safe_float(row, "OBP"),
                    slg=_safe_float(row, "SLG"),
                    ops=_safe_float(row, "OPS"),
                    woba=_safe_float(row, "wOBA"),
                    wrc_plus=_safe_int(row, "wRC+"),
                    war=_safe_float(row, "WAR"),
                    computed_at=now,
                )

                if existing:
                    for k, v in stats_data.items():
                        setattr(existing, k, v)
                else:
                    stat = BattingStatsSeason(
                        player_id=player.id,
                        season_year=season,
                        **stats_data,
                    )
                    session.add(stat)
                count += 1

                if count % 200 == 0:
                    session.flush()

            except Exception as e:
                logger.warning(
                    "Error processing batting row for '%s' (%d): %s",
                    row.get("Name", "?"), season, e,
                )
                skipped += 1
                continue

        session.commit()

    logger.info(
        "Stored %d batting stat records for %d (%d skipped)",
        count, season, skipped,
    )
    return count


def fetch_and_store_pitching_stats(season: int) -> int:
    """Fetch FanGraphs pitching stats for a season and store. Returns count."""
    logger.info("Fetching pitching stats for %d", season)
    try:
        df = pitching_stats(season, qual=0)
    except Exception as e:
        logger.error("pybaseball pitching_stats(%d) failed: %s", season, e)
        raise

    if df is None or df.empty:
        logger.warning("No pitching stats returned for %d", season)
        return 0

    logger.info("Got %d pitching rows from FanGraphs for %d", len(df), season)

    count = 0
    skipped = 0
    now = datetime.now(timezone.utc)
    with SyncSessionLocal() as session:
        for _, row in df.iterrows():
            try:
                name = str(row.get("Name", "")).strip()
                if not name:
                    skipped += 1
                    continue

                player = session.query(Player).filter(Player.full_name == name).first()
                if not player:
                    skipped += 1
                    continue

                existing = (
                    session.query(PitchingStatsSeason)
                    .filter_by(player_id=player.id, season_year=season)
                    .first()
                )

                stats_data = dict(
                    games=_safe_int(row, "G"),
                    gs=_safe_int(row, "GS"),
                    ip=_safe_float(row, "IP"),
                    hits_allowed=_safe_int(row, "H"),
                    er=_safe_int(row, "ER"),
                    bb=_safe_int(row, "BB"),
                    so=_safe_int(row, "SO"),
                    hr_allowed=_safe_int(row, "HR"),
                    wins=_safe_int(row, "W"),
                    losses=_safe_int(row, "L"),
                    saves=_safe_int(row, "SV"),
                    era=_safe_float(row, "ERA"),
                    fip=_safe_float(row, "FIP"),
                    xfip=_safe_float(row, "xFIP"),
                    whip=_safe_float(row, "WHIP"),
                    k_pct=_safe_pct(row, "K%"),
                    bb_pct=_safe_pct(row, "BB%"),
                    war=_safe_float(row, "WAR"),
                    computed_at=now,
                )

                if existing:
                    for k, v in stats_data.items():
                        setattr(existing, k, v)
                else:
                    stat = PitchingStatsSeason(
                        player_id=player.id,
                        season_year=season,
                        **stats_data,
                    )
                    session.add(stat)
                count += 1

                if count % 200 == 0:
                    session.flush()

            except Exception as e:
                logger.warning(
                    "Error processing pitching row for '%s' (%d): %s",
                    row.get("Name", "?"), season, e,
                )
                skipped += 1
                continue

        session.commit()

    logger.info(
        "Stored %d pitching stat records for %d (%d skipped)",
        count, season, skipped,
    )
    return count


def _safe_int(row, key) -> int:
    """Safely convert a DataFrame value to int, handling NaN and missing keys."""
    val = row.get(key)
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return 0
    try:
        return int(val)
    except (ValueError, TypeError):
        return 0


def _safe_float(row, key) -> float | None:
    """Safely convert a DataFrame value to float, handling NaN and missing keys."""
    val = row.get(key)
    if val is None:
        return None
    if isinstance(val, float) and pd.isna(val):
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _safe_pct(row, key) -> float | None:
    """Safely parse a percentage field that may be a float (0.253) or string ('25.3 %').

    Always returns a decimal (0.253), not a whole number (25.3).
    """
    val = row.get(key)
    if val is None:
        return None
    if isinstance(val, float):
        if pd.isna(val):
            return None
        # Already a decimal like 0.253
        if val <= 1.0:
            return val
        # Whole-number percentage like 25.3
        return val / 100.0
    if isinstance(val, str):
        # Strip whitespace and % sign: "25.3 %" -> "25.3"
        cleaned = val.replace("%", "").strip()
        if not cleaned:
            return None
        try:
            num = float(cleaned)
            return num / 100.0 if num > 1.0 else num
        except ValueError:
            return None
    return None
