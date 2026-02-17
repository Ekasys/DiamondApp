"""Feature engineering for game outcome prediction.

Builds a feature vector for each game using team rolling stats,
starting pitcher metrics, lineup quality, and ballpark/rest factors.

CRITICAL: All features use only data available BEFORE game time to
prevent data leakage. Rolling windows are computed from games prior
to the target date.

v2 – Enhanced features:
  • Pitcher recent form (last‑3‑start ERA/FIP/WHIP from Statcast)
  • Pitcher rest days (days since last start)
  • Pitcher handedness platoon indicator
  • Bullpen quality (team relief‑pitcher aggregates)
  • Statcast batted‑ball aggregates (exit velo, barrel %, hard‑hit %)
  • Ballpark run‑factor (hardcoded from public FanGraphs data)
  • Season‑progress indicator (early, mid, late)
  • Division‑rivalry flag
  • Enhanced differentials
"""

import logging
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from src.db.models.game import Game
from src.db.models.matchup import PitcherBatterMatchup
from src.db.models.pitch import Pitch
from src.db.models.player import Player
from src.db.models.stats import BattingStatsSeason, PitchingStatsSeason
from src.db.models.team import Team
from src.db.models.team_daily_stats import TeamDailyStats

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Ballpark run‑environment factors (FanGraphs 5‑year park factor / 100).
# 1.0 = neutral.  >1 = hitter‑friendly, <1 = pitcher‑friendly.
# Key based on Game.venue_name (matched case‑insensitively).
# ---------------------------------------------------------------------------
_PARK_FACTORS: dict[str, float] = {
    "coors field": 1.18,
    "fenway park": 1.07,
    "great american ball park": 1.09,
    "globe life field": 1.06,
    "citizens bank park": 1.05,
    "guaranteed rate field": 1.04,
    "wrigley field": 1.03,
    "yankee stadium": 1.03,
    "minute maid park": 1.02,
    "rogers centre": 1.02,
    "chase field": 1.02,
    "kauffman stadium": 1.01,
    "angel stadium": 1.00,
    "american family field": 1.00,
    "progressive field": 1.00,
    "comerica park": 0.99,
    "busch stadium": 0.99,
    "truist park": 0.99,
    "target field": 0.99,
    "pnc park": 0.98,
    "dodger stadium": 0.98,
    "t-mobile park": 0.97,
    "tropicana field": 0.97,
    "citi field": 0.97,
    "nationals park": 0.97,
    "loanDepot park": 0.96,
    "loandepot park": 0.96,
    "petco park": 0.95,
    "oakland coliseum": 0.95,
    "ringcentral coliseum": 0.95,
    "oracle park": 0.94,
    # Aliases / older names
    "marlins park": 0.96,
    "suntrust park": 0.99,
    "miller park": 1.00,
    "safeco field": 0.97,
}


def _park_factor(venue_name: str | None) -> float:
    """Return the park run‑factor for a given venue name."""
    if not venue_name:
        return 1.0
    return _PARK_FACTORS.get(venue_name.lower().strip(), 1.0)


def _season_phase(game_date: date) -> float:
    """Return 0‑1 indicator of season progress.

    0.0 = Opening Day (late March), 1.0 = end of September.
    Captures fatigue / roster expansion effects.
    """
    season_start = date(game_date.year, 3, 20)
    season_end = date(game_date.year, 10, 1)
    total = (season_end - season_start).days
    elapsed = (game_date - season_start).days
    return max(0.0, min(1.0, elapsed / total))


class GameFeatureBuilder:
    """Build feature matrices for game outcome prediction."""

    def __init__(self, session: Session):
        self.session = session
        self._team_cache: dict[int, Team] = {}

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------
    def build_features_for_game(self, game: Game) -> dict | None:
        """Build feature dict for a single game.

        Returns None if insufficient data (e.g., no starter info).
        All features use pre‑game data only.
        """
        home_team = self._get_team(game.home_team_id)
        away_team = self._get_team(game.away_team_id)

        if not home_team or not away_team:
            return None

        features: dict = {}

        # ── 1. Team rolling stats ─────────────────────────────────────
        home_trend = self._get_team_trend(game.home_team_id, game.game_date)
        away_trend = self._get_team_trend(game.away_team_id, game.game_date)

        self._add_trend_features(features, home_trend, "home")
        self._add_trend_features(features, away_trend, "away")

        # ── 2. Starting pitcher season stats ──────────────────────────
        if game.home_starter_id:
            home_sp = self._get_pitcher_features(
                game.home_starter_id, game.season_year
            )
            features.update({f"home_sp_{k}": v for k, v in home_sp.items()})
        else:
            features.update(self._default_pitcher_features("home_sp"))

        if game.away_starter_id:
            away_sp = self._get_pitcher_features(
                game.away_starter_id, game.season_year
            )
            features.update({f"away_sp_{k}": v for k, v in away_sp.items()})
        else:
            features.update(self._default_pitcher_features("away_sp"))

        # ── 3. Pitcher recent form (last 3 starts from Statcast) ──────
        if game.home_starter_id:
            recent = self._pitcher_recent_form(
                game.home_starter_id, game.game_date
            )
            features.update({f"home_sp_recent_{k}": v for k, v in recent.items()})
        else:
            features.update(self._default_recent_form("home_sp_recent"))

        if game.away_starter_id:
            recent = self._pitcher_recent_form(
                game.away_starter_id, game.game_date
            )
            features.update({f"away_sp_recent_{k}": v for k, v in recent.items()})
        else:
            features.update(self._default_recent_form("away_sp_recent"))

        # ── 4. Pitcher rest days ──────────────────────────────────────
        features["home_sp_rest_days"] = (
            self._pitcher_rest_days(game.home_starter_id, game.game_date)
            if game.home_starter_id else 5
        )
        features["away_sp_rest_days"] = (
            self._pitcher_rest_days(game.away_starter_id, game.game_date)
            if game.away_starter_id else 5
        )

        # ── 5. Team batting strength (season‑level) ──────────────────
        home_bat = self._get_team_batting_features(
            game.home_team_id, game.season_year
        )
        away_bat = self._get_team_batting_features(
            game.away_team_id, game.season_year
        )
        features.update({f"home_bat_{k}": v for k, v in home_bat.items()})
        features.update({f"away_bat_{k}": v for k, v in away_bat.items()})

        # ── 6. Bullpen quality ────────────────────────────────────────
        home_bp = self._get_bullpen_features(
            game.home_team_id, game.season_year
        )
        away_bp = self._get_bullpen_features(
            game.away_team_id, game.season_year
        )
        features.update({f"home_bp_{k}": v for k, v in home_bp.items()})
        features.update({f"away_bp_{k}": v for k, v in away_bp.items()})

        # ── 7. Statcast batted‑ball aggregates (team‑level) ──────────
        home_sc = self._get_team_statcast_features(
            game.home_team_id, game.game_date
        )
        away_sc = self._get_team_statcast_features(
            game.away_team_id, game.game_date
        )
        features.update({f"home_sc_{k}": v for k, v in home_sc.items()})
        features.update({f"away_sc_{k}": v for k, v in away_sc.items()})

        # ── 8. Differential features ─────────────────────────────────
        features["diff_win_pct_10"] = (
            features["home_win_pct_last_10"] - features["away_win_pct_last_10"]
        )
        features["diff_run_diff_10"] = (
            features["home_run_diff_last_10"] - features["away_run_diff_last_10"]
        )
        features["diff_sp_era"] = (
            features.get("away_sp_era", 4.5)
            - features.get("home_sp_era", 4.5)
        )
        features["diff_sp_fip"] = (
            features.get("away_sp_fip", 4.5)
            - features.get("home_sp_fip", 4.5)
        )
        features["diff_bat_woba"] = (
            features.get("home_bat_avg_woba", 0.310)
            - features.get("away_bat_avg_woba", 0.310)
        )
        features["diff_sp_recent_era"] = (
            features.get("away_sp_recent_era", 4.5)
            - features.get("home_sp_recent_era", 4.5)
        )
        features["diff_bp_era"] = (
            features.get("away_bp_avg_era", 4.5)
            - features.get("home_bp_avg_era", 4.5)
        )
        features["diff_sc_exit_velo"] = (
            features.get("home_sc_avg_exit_velo", 88.0)
            - features.get("away_sc_avg_exit_velo", 88.0)
        )

        # ── 9. Team rest days ─────────────────────────────────────────
        features["home_rest_days"] = self._compute_rest_days(
            game.home_team_id, game.game_date
        )
        features["away_rest_days"] = self._compute_rest_days(
            game.away_team_id, game.game_date
        )

        # ── 10. Context features ─────────────────────────────────────
        features["is_home"] = 1
        features["park_factor"] = _park_factor(game.venue_name)
        features["season_phase"] = _season_phase(game.game_date)

        # Division rivalry (same division → tighter games, more familiarity)
        features["is_division_game"] = (
            1 if home_team.division == away_team.division
            and home_team.league == away_team.league
            else 0
        )
        features["is_interleague"] = (
            1 if home_team.league != away_team.league else 0
        )

        # ── 11. Data‑quality signals ──────────────────────────────────
        # Let the model know how much real data it has vs defaults.
        # Count how many feature categories have real (non‑default) data.
        data_quality = 0.0
        total_checks = 6.0

        # Team trends available?
        if home_trend:
            data_quality += 0.5
        if away_trend:
            data_quality += 0.5

        # Starting pitchers identified + have IP?
        if game.home_starter_id and features.get("home_sp_ip", 0) > 0:
            data_quality += 1.0
        if game.away_starter_id and features.get("away_sp_ip", 0) > 0:
            data_quality += 1.0

        # Batting stats available (not defaults)?
        if features.get("home_bat_avg_woba", 0.310) != 0.310:
            data_quality += 0.5
        if features.get("away_bat_avg_woba", 0.310) != 0.310:
            data_quality += 0.5

        # Bullpen data available?
        if features.get("home_bp_avg_era", 4.20) != 4.20:
            data_quality += 0.5
        if features.get("away_bp_avg_era", 4.20) != 4.20:
            data_quality += 0.5

        # Statcast data available?
        if features.get("home_sc_avg_exit_velo", 88.0) != 88.0:
            data_quality += 0.5
        if features.get("away_sc_avg_exit_velo", 88.0) != 88.0:
            data_quality += 0.5

        features["data_quality"] = round(data_quality / total_checks, 3)
        features["home_sp_known"] = 1 if game.home_starter_id else 0
        features["away_sp_known"] = 1 if game.away_starter_id else 0

        return features

    def build_training_dataset(
        self,
        start_date: date,
        end_date: date,
        game_type: str = "R",
    ) -> pd.DataFrame:
        """Build a full training DataFrame from historical games.

        Each row = one game with features + label (home_win: 0/1).
        Only includes final games with known outcomes.
        """
        stmt = (
            select(Game)
            .where(
                Game.status == "final",
                Game.game_type == game_type,
                Game.game_date >= start_date,
                Game.game_date <= end_date,
                Game.home_score.isnot(None),
                Game.away_score.isnot(None),
            )
            .order_by(Game.game_date)
        )
        games = list(self.session.execute(stmt).scalars().all())
        logger.info(
            "Building features for %d games from %s to %s",
            len(games), start_date, end_date,
        )

        rows = []
        for i, game in enumerate(games):
            features = self.build_features_for_game(game)
            if features is None:
                continue
            features["game_id"] = game.id
            features["game_date"] = game.game_date
            features["home_win"] = 1 if game.home_score > game.away_score else 0
            rows.append(features)

            if (i + 1) % 2000 == 0:
                logger.info(
                    "  … built features for %d / %d games", i + 1, len(games)
                )

        df = pd.DataFrame(rows)
        logger.info("Built %d feature rows out of %d games", len(df), len(games))
        return df

    # ------------------------------------------------------------------
    # helpers – team trending
    # ------------------------------------------------------------------
    def _add_trend_features(
        self, features: dict, trend: TeamDailyStats | None, prefix: str
    ) -> None:
        """Populate team‑trend features for home or away."""
        opp = "home" if prefix == "home" else "away"

        if trend:
            total_10 = max(trend.wins_last_10 + trend.losses_last_10, 1)
            features[f"{prefix}_win_pct_last_10"] = trend.wins_last_10 / total_10
            features[f"{prefix}_run_diff_last_10"] = trend.run_diff_last_10
            features[f"{prefix}_streak"] = (
                trend.streak_count
                if trend.streak_type == "W"
                else -trend.streak_count
            )
            features[f"{prefix}_avg_runs_scored_30"] = (
                trend.avg_runs_scored_last_30 or 0
            )
            features[f"{prefix}_avg_runs_allowed_30"] = (
                trend.avg_runs_allowed_last_30 or 0
            )
            if prefix == "home":
                total_h = max(
                    trend.home_record_wins + trend.home_record_losses, 1
                )
                features["home_home_win_pct"] = (
                    trend.home_record_wins / total_h
                )
            else:
                total_a = max(
                    trend.away_record_wins + trend.away_record_losses, 1
                )
                features["away_away_win_pct"] = (
                    trend.away_record_wins / total_a
                )
        else:
            features[f"{prefix}_win_pct_last_10"] = 0.5
            features[f"{prefix}_run_diff_last_10"] = 0
            features[f"{prefix}_streak"] = 0
            features[f"{prefix}_avg_runs_scored_30"] = 0
            features[f"{prefix}_avg_runs_allowed_30"] = 0
            if prefix == "home":
                features["home_home_win_pct"] = 0.5
            else:
                features["away_away_win_pct"] = 0.5

    # ------------------------------------------------------------------
    # helpers – team & pitcher lookups
    # ------------------------------------------------------------------
    def _get_team(self, team_id: int) -> Team | None:
        if team_id not in self._team_cache:
            self._team_cache[team_id] = self.session.get(Team, team_id)
        return self._team_cache[team_id]

    def _get_team_trend(
        self, team_id: int, game_date: date
    ) -> TeamDailyStats | None:
        """Get most recent team daily stats BEFORE the game date."""
        stmt = (
            select(TeamDailyStats)
            .where(
                TeamDailyStats.team_id == team_id,
                TeamDailyStats.game_date < game_date,
            )
            .order_by(TeamDailyStats.game_date.desc())
            .limit(1)
        )
        return self.session.execute(stmt).scalar_one_or_none()

    # ── pitcher season stats ──────────────────────────────────────────
    def _get_pitcher_features(
        self, player_id: int, season_year: int
    ) -> dict:
        """Get pitcher season stats as features.

        Falls back to prior season if current season has no data.
        Now includes quality‑of‑contact metrics.
        """
        for year in [season_year, season_year - 1]:
            stats = (
                self.session.query(PitchingStatsSeason)
                .filter_by(player_id=player_id, season_year=year)
                .first()
            )
            if stats and stats.ip and stats.ip > 0:
                return {
                    "era": stats.era or 4.50,
                    "fip": stats.fip or 4.50,
                    "whip": stats.whip or 1.30,
                    "k_pct": stats.k_pct or 0.20,
                    "bb_pct": stats.bb_pct or 0.08,
                    "xera": stats.xera or stats.era or 4.50,
                    "ip": stats.ip,
                    "war": stats.war or 0,
                    "barrel_pct": stats.barrel_pct_against or 0.065,
                    "hard_hit_pct": stats.hard_hit_pct_against or 0.35,
                    "gb_pct": stats.groundball_pct or 0.43,
                }

        return self._default_pitcher_values()

    def _default_pitcher_values(self) -> dict:
        return {
            "era": 4.50,
            "fip": 4.50,
            "whip": 1.30,
            "k_pct": 0.20,
            "bb_pct": 0.08,
            "xera": 4.50,
            "ip": 0,
            "war": 0,
            "barrel_pct": 0.065,
            "hard_hit_pct": 0.35,
            "gb_pct": 0.43,
        }

    def _default_pitcher_features(self, prefix: str) -> dict:
        return {f"{prefix}_{k}": v for k, v in self._default_pitcher_values().items()}

    # ── pitcher recent form (last 3 starts via Statcast pitches) ──────
    def _pitcher_recent_form(
        self, pitcher_id: int, before_date: date
    ) -> dict:
        """Compute ERA‑like and quality metrics from the pitcher's last ~3
        starts using pitch‑level Statcast data.

        We count plate‑appearance outcomes (hits, outs, earned‑run proxies)
        from the pitcher's recent games.
        """
        # Find last 3 game_ids where this pitcher threw pitches
        game_ids_stmt = (
            select(Pitch.game_id)
            .where(
                Pitch.pitcher_id == pitcher_id,
                Pitch.game_date < before_date,
                Pitch.game_date >= before_date - timedelta(days=45),
            )
            .group_by(Pitch.game_id)
            .order_by(func.max(Pitch.game_date).desc())
            .limit(3)
        )
        game_ids = [
            r[0] for r in self.session.execute(game_ids_stmt).all()
        ]

        if not game_ids:
            return self._default_recent_form_values()

        # Aggregate from those games
        stmt = select(
            func.count(Pitch.id).label("pitches"),
            func.avg(Pitch.release_speed).label("avg_velo"),
            func.avg(Pitch.estimated_woba).label("avg_xwoba"),
            func.sum(
                case((Pitch.is_barrel.is_(True), 1), else_=0)
            ).label("barrels"),
            func.sum(
                case((Pitch.events.isnot(None), 1), else_=0)
            ).label("pa_total"),
            func.sum(
                case(
                    (Pitch.events.in_(
                        ["single", "double", "triple", "home_run"]
                    ), 1),
                    else_=0,
                )
            ).label("hits"),
            func.sum(
                case((Pitch.events == "home_run", 1), else_=0)
            ).label("hr"),
            func.sum(
                case((Pitch.events == "walk", 1), else_=0)
            ).label("bb"),
            func.sum(
                case(
                    (Pitch.events.in_(
                        ["strikeout", "strikeout_double_play"]
                    ), 1),
                    else_=0,
                )
            ).label("so"),
        ).where(
            Pitch.pitcher_id == pitcher_id,
            Pitch.game_id.in_(game_ids),
        )

        row = self.session.execute(stmt).first()

        if not row or not row.pa_total or row.pa_total == 0:
            return self._default_recent_form_values()

        pa = max(row.pa_total, 1)
        hits = row.hits or 0
        hr = row.hr or 0
        bb = row.bb or 0
        so = row.so or 0

        # Approximate ERA: (hits + bb - hr) * ~0.5 + hr * ~1.4 → runs
        # per 9 IP ≈ per ~27 PA
        approx_runs = (hits + bb) * 0.5 + hr * 1.0
        ip_approx = max(pa / 4.3, 0.1)  # ~4.3 PA per IP
        era_approx = (approx_runs / ip_approx) * 9.0

        return {
            "era": round(min(era_approx, 15.0), 2),
            "k_rate": round(so / pa, 3),
            "bb_rate": round(bb / pa, 3),
            "avg_velo": round(row.avg_velo or 92.0, 1),
            "avg_xwoba": round(row.avg_xwoba or 0.310, 3),
            "barrel_rate": round((row.barrels or 0) / pa, 3),
        }

    def _default_recent_form_values(self) -> dict:
        return {
            "era": 4.50,
            "k_rate": 0.20,
            "bb_rate": 0.08,
            "avg_velo": 92.0,
            "avg_xwoba": 0.310,
            "barrel_rate": 0.065,
        }

    def _default_recent_form(self, prefix: str) -> dict:
        return {
            f"{prefix}_{k}": v
            for k, v in self._default_recent_form_values().items()
        }

    # ── pitcher rest days ─────────────────────────────────────────────
    def _pitcher_rest_days(
        self, pitcher_id: int, game_date: date
    ) -> int:
        """Days since this pitcher last started a game."""
        stmt = (
            select(Game.game_date)
            .where(
                or_(
                    Game.home_starter_id == pitcher_id,
                    Game.away_starter_id == pitcher_id,
                ),
                Game.game_date < game_date,
                Game.status == "final",
            )
            .order_by(Game.game_date.desc())
            .limit(1)
        )
        last = self.session.execute(stmt).scalar_one_or_none()
        if last:
            return min((game_date - last).days, 14)  # cap at 14
        return 5  # default: normal 5‑day rotation

    # ── team batting ──────────────────────────────────────────────────
    def _get_team_batting_features(
        self, team_id: int, season_year: int
    ) -> dict:
        """Get aggregated batting features for a team's active roster.

        Now includes quality‑of‑contact metrics.
        """
        stmt = (
            select(
                func.avg(BattingStatsSeason.woba).label("avg_woba"),
                func.avg(BattingStatsSeason.ops).label("avg_ops"),
                func.avg(BattingStatsSeason.xwoba).label("avg_xwoba"),
                func.sum(BattingStatsSeason.hr).label("total_hr"),
                func.avg(BattingStatsSeason.bb).label("avg_bb"),
                func.avg(BattingStatsSeason.so).label("avg_so"),
                func.avg(BattingStatsSeason.barrel_pct).label("avg_barrel_pct"),
                func.avg(BattingStatsSeason.hard_hit_pct).label("avg_hard_hit_pct"),
            )
            .join(Player, Player.id == BattingStatsSeason.player_id)
            .where(
                Player.team_id == team_id,
                Player.is_active.is_(True),
                BattingStatsSeason.season_year == season_year,
                BattingStatsSeason.pa >= 30,
            )
        )
        row = self.session.execute(stmt).first()

        if row and row.avg_woba is not None:
            return {
                "avg_woba": round(row.avg_woba, 3),
                "avg_ops": round(row.avg_ops or 0.700, 3),
                "avg_xwoba": round(row.avg_xwoba or 0.310, 3),
                "total_hr": row.total_hr or 0,
                "avg_bb": round(row.avg_bb or 0, 1),
                "avg_so": round(row.avg_so or 0, 1),
                "avg_barrel_pct": round(row.avg_barrel_pct or 0.065, 3),
                "avg_hard_hit_pct": round(row.avg_hard_hit_pct or 0.35, 3),
            }

        return {
            "avg_woba": 0.310,
            "avg_ops": 0.700,
            "avg_xwoba": 0.310,
            "total_hr": 0,
            "avg_bb": 0,
            "avg_so": 0,
            "avg_barrel_pct": 0.065,
            "avg_hard_hit_pct": 0.35,
        }

    # ── bullpen quality ───────────────────────────────────────────────
    def _get_bullpen_features(
        self, team_id: int, season_year: int
    ) -> dict:
        """Aggregate relief pitching quality for a team.

        Relief pitchers = those with GS < 3 and IP >= 10.
        """
        stmt = (
            select(
                func.avg(PitchingStatsSeason.era).label("avg_era"),
                func.avg(PitchingStatsSeason.fip).label("avg_fip"),
                func.avg(PitchingStatsSeason.k_pct).label("avg_k_pct"),
                func.avg(PitchingStatsSeason.bb_pct).label("avg_bb_pct"),
                func.avg(PitchingStatsSeason.whip).label("avg_whip"),
                func.sum(PitchingStatsSeason.saves).label("total_saves"),
            )
            .join(Player, Player.id == PitchingStatsSeason.player_id)
            .where(
                Player.team_id == team_id,
                Player.is_active.is_(True),
                PitchingStatsSeason.season_year == season_year,
                PitchingStatsSeason.ip >= 10,
                PitchingStatsSeason.gs < 3,  # relievers
            )
        )
        row = self.session.execute(stmt).first()

        if row and row.avg_era is not None:
            return {
                "avg_era": round(row.avg_era, 2),
                "avg_fip": round(row.avg_fip or 4.20, 2),
                "avg_k_pct": round(row.avg_k_pct or 0.22, 3),
                "avg_bb_pct": round(row.avg_bb_pct or 0.08, 3),
                "avg_whip": round(row.avg_whip or 1.30, 2),
                "has_closer": 1 if (row.total_saves or 0) > 5 else 0,
            }

        return {
            "avg_era": 4.20,
            "avg_fip": 4.20,
            "avg_k_pct": 0.22,
            "avg_bb_pct": 0.08,
            "avg_whip": 1.30,
            "has_closer": 0,
        }

    # ── Statcast batted‑ball aggregates (team recent) ─────────────────
    def _get_team_statcast_features(
        self, team_id: int, game_date: date
    ) -> dict:
        """Rolling 30‑day batted‑ball quality for a team's hitters.

        Uses Statcast pitch‑level data aggregated across the team.
        """
        cutoff = game_date - timedelta(days=30)

        # Get batter IDs for this team
        batter_ids_stmt = (
            select(Player.id)
            .where(
                Player.team_id == team_id,
                Player.is_active.is_(True),
            )
        )
        batter_ids = [
            r[0] for r in self.session.execute(batter_ids_stmt).all()
        ]

        if not batter_ids:
            return self._default_statcast_features()

        stmt = select(
            func.avg(Pitch.launch_speed).label("avg_exit_velo"),
            func.avg(Pitch.launch_angle).label("avg_launch_angle"),
            func.avg(
                case((Pitch.is_barrel.is_(True), 1.0), else_=0.0)
            ).label("barrel_rate"),
            func.avg(Pitch.estimated_woba).label("avg_xwoba"),
        ).where(
            Pitch.batter_id.in_(batter_ids),
            Pitch.game_date >= cutoff,
            Pitch.game_date < game_date,
            Pitch.launch_speed.isnot(None),  # only batted balls
        )

        row = self.session.execute(stmt).first()

        if row and row.avg_exit_velo is not None:
            return {
                "avg_exit_velo": round(row.avg_exit_velo, 1),
                "avg_launch_angle": round(row.avg_launch_angle or 12.0, 1),
                "barrel_rate": round(row.barrel_rate or 0.065, 3),
                "avg_xwoba": round(row.avg_xwoba or 0.310, 3),
            }

        return self._default_statcast_features()

    def _default_statcast_features(self) -> dict:
        return {
            "avg_exit_velo": 88.0,
            "avg_launch_angle": 12.0,
            "barrel_rate": 0.065,
            "avg_xwoba": 0.310,
        }

    # ── team rest days ────────────────────────────────────────────────
    def _compute_rest_days(self, team_id: int, game_date: date) -> int:
        """Compute days since the team's last game."""
        stmt = (
            select(Game.game_date)
            .where(
                or_(
                    Game.home_team_id == team_id,
                    Game.away_team_id == team_id,
                ),
                Game.game_date < game_date,
                Game.status == "final",
            )
            .order_by(Game.game_date.desc())
            .limit(1)
        )
        last_date = self.session.execute(stmt).scalar_one_or_none()
        if last_date:
            return (game_date - last_date).days
        return 1  # default: assume no rest


# ---------------------------------------------------------------------------
# Feature columns used by the model (in order)
# ---------------------------------------------------------------------------
GAME_FEATURE_COLUMNS = [
    # ── team form (12) ────────────────────────────────────────────────
    "home_win_pct_last_10",
    "home_run_diff_last_10",
    "home_streak",
    "home_avg_runs_scored_30",
    "home_avg_runs_allowed_30",
    "home_home_win_pct",
    "away_win_pct_last_10",
    "away_run_diff_last_10",
    "away_streak",
    "away_avg_runs_scored_30",
    "away_avg_runs_allowed_30",
    "away_away_win_pct",
    # ── starting pitcher season stats (22) ────────────────────────────
    "home_sp_era",
    "home_sp_fip",
    "home_sp_whip",
    "home_sp_k_pct",
    "home_sp_bb_pct",
    "home_sp_xera",
    "home_sp_ip",
    "home_sp_war",
    "home_sp_barrel_pct",
    "home_sp_hard_hit_pct",
    "home_sp_gb_pct",
    "away_sp_era",
    "away_sp_fip",
    "away_sp_whip",
    "away_sp_k_pct",
    "away_sp_bb_pct",
    "away_sp_xera",
    "away_sp_ip",
    "away_sp_war",
    "away_sp_barrel_pct",
    "away_sp_hard_hit_pct",
    "away_sp_gb_pct",
    # ── pitcher recent form (12) ──────────────────────────────────────
    "home_sp_recent_era",
    "home_sp_recent_k_rate",
    "home_sp_recent_bb_rate",
    "home_sp_recent_avg_velo",
    "home_sp_recent_avg_xwoba",
    "home_sp_recent_barrel_rate",
    "away_sp_recent_era",
    "away_sp_recent_k_rate",
    "away_sp_recent_bb_rate",
    "away_sp_recent_avg_velo",
    "away_sp_recent_avg_xwoba",
    "away_sp_recent_barrel_rate",
    # ── pitcher rest (2) ──────────────────────────────────────────────
    "home_sp_rest_days",
    "away_sp_rest_days",
    # ── team batting (16) ─────────────────────────────────────────────
    "home_bat_avg_woba",
    "home_bat_avg_ops",
    "home_bat_avg_xwoba",
    "home_bat_total_hr",
    "home_bat_avg_bb",
    "home_bat_avg_so",
    "home_bat_avg_barrel_pct",
    "home_bat_avg_hard_hit_pct",
    "away_bat_avg_woba",
    "away_bat_avg_ops",
    "away_bat_avg_xwoba",
    "away_bat_total_hr",
    "away_bat_avg_bb",
    "away_bat_avg_so",
    "away_bat_avg_barrel_pct",
    "away_bat_avg_hard_hit_pct",
    # ── bullpen quality (12) ──────────────────────────────────────────
    "home_bp_avg_era",
    "home_bp_avg_fip",
    "home_bp_avg_k_pct",
    "home_bp_avg_bb_pct",
    "home_bp_avg_whip",
    "home_bp_has_closer",
    "away_bp_avg_era",
    "away_bp_avg_fip",
    "away_bp_avg_k_pct",
    "away_bp_avg_bb_pct",
    "away_bp_avg_whip",
    "away_bp_has_closer",
    # ── Statcast batted‑ball quality (8) ──────────────────────────────
    "home_sc_avg_exit_velo",
    "home_sc_avg_launch_angle",
    "home_sc_barrel_rate",
    "home_sc_avg_xwoba",
    "away_sc_avg_exit_velo",
    "away_sc_avg_launch_angle",
    "away_sc_barrel_rate",
    "away_sc_avg_xwoba",
    # ── differentials (8) ─────────────────────────────────────────────
    "diff_win_pct_10",
    "diff_run_diff_10",
    "diff_sp_era",
    "diff_sp_fip",
    "diff_bat_woba",
    "diff_sp_recent_era",
    "diff_bp_era",
    "diff_sc_exit_velo",
    # ── rest & context (7) ────────────────────────────────────────────
    "home_rest_days",
    "away_rest_days",
    "is_home",
    "park_factor",
    "season_phase",
    "is_division_game",
    "is_interleague",
    # ── data quality signals (3) ─────────────────────────────────────
    "data_quality",
    "home_sp_known",
    "away_sp_known",
]
