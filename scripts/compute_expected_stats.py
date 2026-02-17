"""Compute expected stats (xBA, xwOBA, xERA) from Statcast pitch data.

Usage:
    python -m scripts.compute_expected_stats [--start-year 2018] [--end-year 2025]

Aggregates pitch-level xBA and xwOBA from the pitches table into
BattingStatsSeason and PitchingStatsSeason rows. This fills in the
xba, xwoba, xera, and xwoba_allowed columns that the regression
candidates page needs.
"""

import argparse
import logging
from datetime import date

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description="Compute expected stats from Statcast")
    parser.add_argument("--start-year", type=int, default=2018)
    parser.add_argument("--end-year", type=int, default=date.today().year)
    args = parser.parse_args()

    from src.analytics.expected_stats import ExpectedStatsCalculator
    from src.db.engine import SyncSessionLocal

    total_batting = 0
    total_pitching = 0

    for year in range(args.start_year, args.end_year + 1):
        logger.info("Computing expected stats for %d …", year)
        with SyncSessionLocal() as session:
            calc = ExpectedStatsCalculator(session)
            batting = calc.update_season_batting_xstats(year)
            pitching = calc.update_season_pitching_xstats(year)

        logger.info(
            "  %d: %d batters updated, %d pitchers updated",
            year, batting, pitching,
        )
        total_batting += batting
        total_pitching += pitching

    logger.info(
        "=== Done: %d batter rows and %d pitcher rows updated across %d-%d ===",
        total_batting, total_pitching, args.start_year, args.end_year,
    )


if __name__ == "__main__":
    main()
