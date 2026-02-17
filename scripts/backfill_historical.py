"""Run historical data backfill.

Usage:
    python -m scripts.backfill_historical
    python -m scripts.backfill_historical --start-year 2024 --end-year 2026
    python -m scripts.backfill_historical --status
    python -m scripts.backfill_historical --step "statcast:2022:03-20_03-26"
    python -m scripts.backfill_historical --force
"""

import argparse
import logging

from src.ingestion.backfill import backfill_all, print_backfill_status


def main():
    parser = argparse.ArgumentParser(description="Backfill historical MLB data")
    parser.add_argument("--start-year", type=int, default=2023)
    parser.add_argument("--end-year", type=int, default=2026)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-run already completed steps",
    )
    parser.add_argument(
        "--step",
        type=str,
        default=None,
        help="Run only a specific step (e.g. 'statcast:2022:03-20_03-26')",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print backfill progress table and exit",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.status:
        print_backfill_status()
        return

    backfill_all(
        start_year=args.start_year,
        end_year=args.end_year,
        force=args.force,
        only_step=args.step,
    )


if __name__ == "__main__":
    main()
