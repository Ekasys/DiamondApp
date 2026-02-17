"""Expected stats computation from Statcast pitch-level data.

Aggregates pitch-level xBA and xwOBA from the pitches table into
player-season expected stats, and flags over/underperformers.
"""

from datetime import datetime, timezone

from sqlalchemy import Float, Integer, String, case, cast, func, select
from sqlalchemy.orm import Session

from src.db.models.pitch import Pitch
from src.db.models.player import Player
from src.db.models.stats import BattingStatsSeason, PitchingStatsSeason


class ExpectedStatsCalculator:
    """Compute expected stats (xBA, xwOBA, xERA) from Statcast data."""

    def __init__(self, session: Session):
        self.session = session

    def compute_batter_expected_stats(
        self, season_year: int, min_pa: int = 50
    ) -> list[dict]:
        """Aggregate xBA and xwOBA for batters from pitch-level data.

        Only includes at-bat-ending pitches (events IS NOT NULL) for xBA.
        Uses woba_denom for xwOBA denominator.

        Returns list of dicts with player_id, xba, xwoba, actual_avg,
        actual_woba, and over/underperformance deltas.
        """
        # xBA: average of estimated_ba on batted-ball events
        # xwOBA: sum(estimated_woba * woba_denom) / sum(woba_denom) on PA-ending events
        stmt = (
            select(
                Pitch.batter_id.label("player_id"),
                func.count(
                    case((Pitch.events.isnot(None), 1))
                ).label("pa_events"),
                func.avg(
                    case(
                        (
                            Pitch.estimated_ba.isnot(None),
                            Pitch.estimated_ba,
                        )
                    )
                ).label("xba"),
                func.sum(
                    case(
                        (
                            Pitch.estimated_woba.isnot(None),
                            Pitch.estimated_woba,
                        ),
                        else_=0.0,
                    )
                    * func.coalesce(Pitch.woba_denom, 0)
                ).label("xwoba_num"),
                func.sum(
                    func.coalesce(Pitch.woba_denom, 0)
                ).label("xwoba_denom"),
            )
            .where(Pitch.season_year == season_year)
            .where(Pitch.events.isnot(None))
            .group_by(Pitch.batter_id)
            .having(
                func.count(case((Pitch.events.isnot(None), 1))) >= min_pa
            )
        )

        rows = self.session.execute(stmt).all()

        results = []
        for row in rows:
            xwoba = (
                row.xwoba_num / row.xwoba_denom
                if row.xwoba_denom and row.xwoba_denom > 0
                else None
            )
            results.append(
                {
                    "player_id": row.player_id,
                    "xba": round(row.xba, 3) if row.xba else None,
                    "xwoba": round(xwoba, 3) if xwoba else None,
                    "pa_events": row.pa_events,
                }
            )

        return results

    def compute_pitcher_expected_stats(
        self, season_year: int, min_batters_faced: int = 50
    ) -> list[dict]:
        """Aggregate xwOBA-against and xERA for pitchers from pitch-level data.

        xERA is estimated from xwOBA-against using the FIP-style conversion:
        xERA ~ (xwOBA_against - 0.310) / 0.025 + league_avg_era
        This is a simplified approximation.

        Returns list of dicts with player_id, xwoba_against, xera.
        """
        LEAGUE_AVG_ERA = 4.20  # approximate
        WOBA_SCALE_CENTER = 0.310
        WOBA_SCALE_FACTOR = 0.025

        stmt = (
            select(
                Pitch.pitcher_id.label("player_id"),
                func.count(
                    case((Pitch.events.isnot(None), 1))
                ).label("bf"),
                func.sum(
                    case(
                        (
                            Pitch.estimated_woba.isnot(None),
                            Pitch.estimated_woba,
                        ),
                        else_=0.0,
                    )
                    * func.coalesce(Pitch.woba_denom, 0)
                ).label("xwoba_num"),
                func.sum(
                    func.coalesce(Pitch.woba_denom, 0)
                ).label("xwoba_denom"),
            )
            .where(Pitch.season_year == season_year)
            .where(Pitch.events.isnot(None))
            .group_by(Pitch.pitcher_id)
            .having(
                func.count(case((Pitch.events.isnot(None), 1))) >= min_batters_faced
            )
        )

        rows = self.session.execute(stmt).all()

        results = []
        for row in rows:
            xwoba_against = (
                row.xwoba_num / row.xwoba_denom
                if row.xwoba_denom and row.xwoba_denom > 0
                else None
            )
            xera = None
            if xwoba_against is not None:
                xera = max(
                    0.0,
                    (xwoba_against - WOBA_SCALE_CENTER) / WOBA_SCALE_FACTOR
                    + LEAGUE_AVG_ERA,
                )
                xera = round(xera, 2)

            results.append(
                {
                    "player_id": row.player_id,
                    "xwoba_against": (
                        round(xwoba_against, 3) if xwoba_against else None
                    ),
                    "xera": xera,
                    "batters_faced": row.bf,
                }
            )

        return results

    def update_season_batting_xstats(self, season_year: int) -> int:
        """Compute and store xBA/xwOBA on BattingStatsSeason rows.

        Returns number of records updated.
        """
        batter_xstats = self.compute_batter_expected_stats(season_year)
        updated = 0
        now = datetime.now(timezone.utc)

        for entry in batter_xstats:
            row = (
                self.session.query(BattingStatsSeason)
                .filter_by(player_id=entry["player_id"], season_year=season_year)
                .first()
            )
            if row:
                row.xba = entry["xba"]
                row.xwoba = entry["xwoba"]
                row.computed_at = now
                updated += 1

        self.session.commit()
        return updated

    def update_season_pitching_xstats(self, season_year: int) -> int:
        """Compute and store xERA/xwOBA-against on PitchingStatsSeason rows.

        Returns number of records updated.
        """
        pitcher_xstats = self.compute_pitcher_expected_stats(season_year)
        updated = 0
        now = datetime.now(timezone.utc)

        for entry in pitcher_xstats:
            row = (
                self.session.query(PitchingStatsSeason)
                .filter_by(player_id=entry["player_id"], season_year=season_year)
                .first()
            )
            if row:
                row.xera = entry["xera"]
                row.xwoba_allowed = entry["xwoba_against"]
                row.computed_at = now
                updated += 1

        self.session.commit()
        return updated

    def get_regression_candidates(
        self, season_year: int, threshold: float = 0.030, min_pa: int = 100
    ) -> dict[str, list[dict]]:
        """Find batters whose actual stats diverge significantly from expected.

        Returns dict with 'overperformers' and 'underperformers' lists.
        Overperformers have actual wOBA much higher than xwOBA (due for regression down).
        Underperformers have actual wOBA much lower than xwOBA (due for regression up).
        """
        stmt = (
            select(
                BattingStatsSeason.player_id,
                Player.full_name,
                BattingStatsSeason.avg,
                BattingStatsSeason.xba,
                BattingStatsSeason.woba,
                BattingStatsSeason.xwoba,
                BattingStatsSeason.pa,
            )
            .join(Player, Player.id == BattingStatsSeason.player_id)
            .where(BattingStatsSeason.season_year == season_year)
            .where(BattingStatsSeason.pa >= min_pa)
            .where(BattingStatsSeason.woba.isnot(None))
            .where(BattingStatsSeason.xwoba.isnot(None))
        )

        rows = self.session.execute(stmt).all()

        overperformers = []
        underperformers = []

        for row in rows:
            delta = row.woba - row.xwoba
            entry = {
                "player_id": row.player_id,
                "full_name": row.full_name,
                "avg": row.avg,
                "xba": row.xba,
                "woba": round(row.woba, 3),
                "xwoba": round(row.xwoba, 3),
                "delta": round(delta, 3),
                "pa": row.pa,
            }
            if delta >= threshold:
                overperformers.append(entry)
            elif delta <= -threshold:
                underperformers.append(entry)

        overperformers.sort(key=lambda x: x["delta"], reverse=True)
        underperformers.sort(key=lambda x: x["delta"])

        return {
            "overperformers": overperformers,
            "underperformers": underperformers,
        }
