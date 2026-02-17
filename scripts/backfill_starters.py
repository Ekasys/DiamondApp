"""Backfill starting pitcher and decision pitcher IDs for historical games.

Usage:
    python -m scripts.backfill_starters [--start-year 2018] [--end-year 2025]

Re-fetches schedule data from the MLB Stats API for each month and updates
the games table with home_starter_id, away_starter_id, winning_pitcher_id,
losing_pitcher_id, and save_pitcher_id by matching pitcher names to the
players table.
"""

import argparse
import logging
import time
from datetime import date, timedelta

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description="Backfill starter IDs from MLB API")
    parser.add_argument("--start-year", type=int, default=2018)
    parser.add_argument("--end-year", type=int, default=date.today().year)
    args = parser.parse_args()

    import statsapi
    from src.db.engine import SyncSessionLocal
    from src.db.models.game import Game
    from src.db.models.player import Player

    # Build a name→ID cache from the players table
    with SyncSessionLocal() as session:
        players = session.query(Player.id, Player.full_name).all()
        name_to_id = {p.full_name: p.id for p in players}
    logger.info("Loaded %d players into name cache", len(name_to_id))

    total_updated = 0
    total_matched = 0
    total_unmatched_names = set()

    for year in range(args.start_year, args.end_year + 1):
        # Process month by month to avoid API rate limits
        for month in range(3, 11):  # March through October
            start = date(year, month, 1)
            if month == 10:
                end = date(year, 10, 31)
            else:
                end = date(year, month + 1, 1) - timedelta(days=1)

            # Don't fetch future dates
            if start > date.today():
                break

            end = min(end, date.today())

            try:
                sched = statsapi.schedule(
                    start_date=start.strftime("%Y-%m-%d"),
                    end_date=end.strftime("%Y-%m-%d"),
                )
            except Exception as e:
                logger.warning("API error for %s to %s: %s", start, end, e)
                time.sleep(2)
                continue

            if not sched:
                continue

            # Build a mapping: mlb_game_pk → pitcher info
            game_pitchers = {}
            for g in sched:
                gpk = g.get("game_id")
                if not gpk:
                    continue

                pitchers = {}
                for field, col in [
                    ("home_probable_pitcher", "home_starter_id"),
                    ("away_probable_pitcher", "away_starter_id"),
                    ("winning_pitcher", "winning_pitcher_id"),
                    ("losing_pitcher", "losing_pitcher_id"),
                    ("save_pitcher", "save_pitcher_id"),
                ]:
                    name = g.get(field)
                    if name and name in name_to_id:
                        pitchers[col] = name_to_id[name]
                        total_matched += 1
                    elif name:
                        total_unmatched_names.add(name)

                if pitchers:
                    game_pitchers[gpk] = pitchers

            if not game_pitchers:
                continue

            # Update the database
            updated = 0
            with SyncSessionLocal() as session:
                for gpk, pitchers in game_pitchers.items():
                    game = session.query(Game).filter_by(mlb_game_pk=gpk).first()
                    if not game:
                        continue

                    changed = False
                    for col, pid in pitchers.items():
                        if getattr(game, col) is None:
                            setattr(game, col, pid)
                            changed = True

                    if changed:
                        updated += 1

                session.commit()

            total_updated += updated

            if updated > 0:
                logger.info(
                    "  %s %d-%02d: updated %d games from %d schedule entries",
                    year, year, month, updated, len(sched),
                )

            # Be nice to the API
            time.sleep(0.5)

        logger.info(
            "Year %d complete: %d games updated so far", year, total_updated
        )

    logger.info("=" * 60)
    logger.info(
        "Done: %d games updated, %d pitcher names matched",
        total_updated, total_matched,
    )
    if total_unmatched_names:
        logger.info(
            "%d pitcher names not found in players table (sample: %s)",
            len(total_unmatched_names),
            list(total_unmatched_names)[:10],
        )

    # Show results
    with SyncSessionLocal() as session:
        total = session.query(Game).filter(Game.status == "final").count()
        with_sp = session.query(Game).filter(
            Game.status == "final",
            Game.home_starter_id.isnot(None),
        ).count()
        logger.info(
            "Games with starters: %d / %d (%.1f%%)",
            with_sp, total, with_sp / max(total, 1) * 100,
        )


if __name__ == "__main__":
    main()
