"""Feature engineering for player stat projections.

Uses weighted multi-year stats for projection models.
Marcel-style weighting: current year 5x, year-1 4x, year-2 3x,
regressed toward league average.
"""

import logging

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db.models.player import Player
from src.db.models.stats import BattingStatsSeason, PitchingStatsSeason

logger = logging.getLogger(__name__)

# League averages (approximate, used for regression)
LEAGUE_AVG_BATTING = {
    "avg": 0.248,
    "obp": 0.315,
    "slg": 0.400,
    "ops": 0.715,
    "woba": 0.310,
    "xwoba": 0.310,
    "hr_rate": 0.030,  # HR per PA
    "bb_rate": 0.085,
    "so_rate": 0.225,
}

LEAGUE_AVG_PITCHING = {
    "era": 4.20,
    "fip": 4.20,
    "whip": 1.28,
    "k_pct": 0.22,
    "bb_pct": 0.08,
    "xera": 4.20,
    "hr_rate": 0.030,  # HR/9
}

# Marcel weights for multi-year aggregation
YEAR_WEIGHTS = {0: 5, 1: 4, 2: 3}  # current, year-1, year-2
REGRESSION_PA = 200  # PA of league average to regress toward (batters)
REGRESSION_IP = 60   # IP of league average to regress toward (pitchers)


class PlayerFeatureBuilder:
    """Build feature sets for player stat projections."""

    def __init__(self, session: Session):
        self.session = session

    def build_batter_projection_features(
        self, season_year: int, min_pa: int = 100
    ) -> pd.DataFrame:
        """Build weighted multi-year features for all qualifying batters.

        Uses Marcel-style weighting: weight recent seasons more heavily,
        regress toward league average, apply age adjustment.
        """
        # Get all active batters with stats in the window
        years = [season_year - 1, season_year - 2, season_year - 3]
        players = self._get_batters_with_stats(years, min_pa)

        rows = []
        for player_id, player_name, birth_date in players:
            weighted = self._compute_weighted_batting(player_id, years)
            if weighted is None:
                continue

            age = season_year - birth_date.year if birth_date else 28
            age_adj = self._age_adjustment_batter(age)

            row = {
                "player_id": player_id,
                "player_name": player_name,
                "age": age,
                "age_adj": age_adj,
                "weighted_pa": weighted["weighted_pa"],
            }

            # Apply regression toward league avg
            reliability = weighted["weighted_pa"] / (
                weighted["weighted_pa"] + REGRESSION_PA
            )

            for stat, lg_avg in LEAGUE_AVG_BATTING.items():
                raw = weighted.get(stat, lg_avg)
                regressed = reliability * raw + (1 - reliability) * lg_avg
                row[f"feat_{stat}"] = regressed

            # Age-adjusted features
            row["feat_avg_age_adj"] = row["feat_avg"] * age_adj
            row["feat_woba_age_adj"] = row["feat_woba"] * age_adj

            # Trend features (year-over-year change)
            trend = self._compute_batting_trend(player_id, years)
            row["feat_woba_trend"] = trend.get("woba_trend", 0)
            row["feat_hr_rate_trend"] = trend.get("hr_rate_trend", 0)

            rows.append(row)

        df = pd.DataFrame(rows)
        logger.info(
            "Built batter projection features: %d players for %d",
            len(df), season_year,
        )
        return df

    def build_pitcher_projection_features(
        self, season_year: int, min_ip: int = 30
    ) -> pd.DataFrame:
        """Build weighted multi-year features for all qualifying pitchers."""
        years = [season_year - 1, season_year - 2, season_year - 3]
        pitchers = self._get_pitchers_with_stats(years, min_ip)

        rows = []
        for player_id, player_name, birth_date in pitchers:
            weighted = self._compute_weighted_pitching(player_id, years)
            if weighted is None:
                continue

            age = season_year - birth_date.year if birth_date else 28
            age_adj = self._age_adjustment_pitcher(age)

            row = {
                "player_id": player_id,
                "player_name": player_name,
                "age": age,
                "age_adj": age_adj,
                "weighted_ip": weighted["weighted_ip"],
            }

            reliability = weighted["weighted_ip"] / (
                weighted["weighted_ip"] + REGRESSION_IP
            )

            for stat, lg_avg in LEAGUE_AVG_PITCHING.items():
                raw = weighted.get(stat, lg_avg)
                regressed = reliability * raw + (1 - reliability) * lg_avg
                row[f"feat_{stat}"] = regressed

            row["feat_era_age_adj"] = row["feat_era"] * age_adj
            row["feat_k_pct_age_adj"] = row["feat_k_pct"] * age_adj

            trend = self._compute_pitching_trend(player_id, years)
            row["feat_era_trend"] = trend.get("era_trend", 0)
            row["feat_k_pct_trend"] = trend.get("k_pct_trend", 0)

            rows.append(row)

        df = pd.DataFrame(rows)
        logger.info(
            "Built pitcher projection features: %d players for %d",
            len(df), season_year,
        )
        return df

    def _get_batters_with_stats(
        self, years: list[int], min_pa: int
    ) -> list[tuple]:
        stmt = (
            select(
                Player.id,
                Player.full_name,
                Player.birth_date,
            )
            .join(BattingStatsSeason, BattingStatsSeason.player_id == Player.id)
            .where(
                BattingStatsSeason.season_year.in_(years),
                BattingStatsSeason.pa >= min_pa,
                Player.is_active.is_(True),
            )
            .group_by(Player.id, Player.full_name, Player.birth_date)
        )
        return list(self.session.execute(stmt).all())

    def _get_pitchers_with_stats(
        self, years: list[int], min_ip: int
    ) -> list[tuple]:
        stmt = (
            select(
                Player.id,
                Player.full_name,
                Player.birth_date,
            )
            .join(PitchingStatsSeason, PitchingStatsSeason.player_id == Player.id)
            .where(
                PitchingStatsSeason.season_year.in_(years),
                PitchingStatsSeason.ip >= min_ip,
                Player.is_active.is_(True),
            )
            .group_by(Player.id, Player.full_name, Player.birth_date)
        )
        return list(self.session.execute(stmt).all())

    def _compute_weighted_batting(
        self, player_id: int, years: list[int]
    ) -> dict | None:
        """Marcel-style weighted average of batting stats across years."""
        stats_by_year = {}
        for year in years:
            s = (
                self.session.query(BattingStatsSeason)
                .filter_by(player_id=player_id, season_year=year)
                .first()
            )
            if s and s.pa and s.pa > 0:
                stats_by_year[year] = s

        if not stats_by_year:
            return None

        total_weight = 0
        weighted_sums = {}
        weighted_pa = 0

        for i, year in enumerate(years):
            if year not in stats_by_year:
                continue
            s = stats_by_year[year]
            w = YEAR_WEIGHTS.get(i, 1)
            total_weight += w
            weighted_pa += s.pa * w

            for stat in ["avg", "obp", "slg", "ops", "woba", "xwoba"]:
                val = getattr(s, stat, None)
                if val is not None:
                    weighted_sums[stat] = weighted_sums.get(stat, 0) + val * w

            # Rate stats
            if s.pa > 0:
                hr_rate = s.hr / s.pa
                bb_rate = s.bb / s.pa
                so_rate = s.so / s.pa
                weighted_sums["hr_rate"] = (
                    weighted_sums.get("hr_rate", 0) + hr_rate * w
                )
                weighted_sums["bb_rate"] = (
                    weighted_sums.get("bb_rate", 0) + bb_rate * w
                )
                weighted_sums["so_rate"] = (
                    weighted_sums.get("so_rate", 0) + so_rate * w
                )

        if total_weight == 0:
            return None

        result = {k: v / total_weight for k, v in weighted_sums.items()}
        result["weighted_pa"] = weighted_pa / total_weight
        return result

    def _compute_weighted_pitching(
        self, player_id: int, years: list[int]
    ) -> dict | None:
        """Marcel-style weighted average of pitching stats across years."""
        stats_by_year = {}
        for year in years:
            s = (
                self.session.query(PitchingStatsSeason)
                .filter_by(player_id=player_id, season_year=year)
                .first()
            )
            if s and s.ip and s.ip > 0:
                stats_by_year[year] = s

        if not stats_by_year:
            return None

        total_weight = 0
        weighted_sums = {}
        weighted_ip = 0

        for i, year in enumerate(years):
            if year not in stats_by_year:
                continue
            s = stats_by_year[year]
            w = YEAR_WEIGHTS.get(i, 1)
            total_weight += w
            weighted_ip += s.ip * w

            for stat in ["era", "fip", "whip", "k_pct", "bb_pct", "xera"]:
                val = getattr(s, stat, None)
                if val is not None:
                    weighted_sums[stat] = weighted_sums.get(stat, 0) + val * w

            if s.ip > 0:
                hr_rate = (s.hr_allowed / s.ip) * 9
                weighted_sums["hr_rate"] = (
                    weighted_sums.get("hr_rate", 0) + hr_rate * w
                )

        if total_weight == 0:
            return None

        result = {k: v / total_weight for k, v in weighted_sums.items()}
        result["weighted_ip"] = weighted_ip / total_weight
        return result

    def _compute_batting_trend(
        self, player_id: int, years: list[int]
    ) -> dict:
        """Year-over-year trend in key batting stats."""
        y1 = (
            self.session.query(BattingStatsSeason)
            .filter_by(player_id=player_id, season_year=years[0])
            .first()
        )
        y2 = (
            self.session.query(BattingStatsSeason)
            .filter_by(player_id=player_id, season_year=years[1])
            .first()
        )

        trend = {}
        if y1 and y2 and y1.woba and y2.woba:
            trend["woba_trend"] = y1.woba - y2.woba
        else:
            trend["woba_trend"] = 0

        if y1 and y2 and y1.pa and y2.pa and y1.pa > 0 and y2.pa > 0:
            trend["hr_rate_trend"] = (y1.hr / y1.pa) - (y2.hr / y2.pa)
        else:
            trend["hr_rate_trend"] = 0

        return trend

    def _compute_pitching_trend(
        self, player_id: int, years: list[int]
    ) -> dict:
        y1 = (
            self.session.query(PitchingStatsSeason)
            .filter_by(player_id=player_id, season_year=years[0])
            .first()
        )
        y2 = (
            self.session.query(PitchingStatsSeason)
            .filter_by(player_id=player_id, season_year=years[1])
            .first()
        )

        trend = {}
        if y1 and y2 and y1.era is not None and y2.era is not None:
            trend["era_trend"] = y1.era - y2.era
        else:
            trend["era_trend"] = 0

        if y1 and y2 and y1.k_pct is not None and y2.k_pct is not None:
            trend["k_pct_trend"] = y1.k_pct - y2.k_pct
        else:
            trend["k_pct_trend"] = 0

        return trend

    @staticmethod
    def _age_adjustment_batter(age: int) -> float:
        """Age curve multiplier for batters. Peak at 27."""
        if age <= 27:
            return 1.0 + (27 - age) * 0.003
        else:
            return 1.0 - (age - 27) * 0.005

    @staticmethod
    def _age_adjustment_pitcher(age: int) -> float:
        """Age curve multiplier for pitchers. Peak at 26.

        For ERA/FIP (lower is better), values < 1 are good for young pitchers.
        """
        if age <= 26:
            return 1.0 - (26 - age) * 0.003
        else:
            return 1.0 + (age - 26) * 0.006
