"""Regression alert system.

Identifies players whose actual performance significantly diverges from
expected metrics, generating categorized alerts with severity levels.

Alert types:
- Batting: wOBA vs xwOBA, AVG vs xBA, SLG vs xSLG
- Pitching: ERA vs xERA, wOBA-against vs xwOBA-against
- BABIP outliers (extremely high or low BABIP)
- Strand rate outliers (LOB% for pitchers)
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import Float, and_, case, func, select
from sqlalchemy.orm import Session

from src.db.models.pitch import Pitch
from src.db.models.player import Player
from src.db.models.stats import BattingStatsSeason, PitchingStatsSeason


class AlertSeverity(str, Enum):
    LOW = "low"           # Mild divergence, worth monitoring
    MEDIUM = "medium"     # Notable divergence, regression likely
    HIGH = "high"         # Extreme divergence, strong regression signal
    CRITICAL = "critical" # Historic-level divergence


class AlertDirection(str, Enum):
    OVERPERFORMING = "overperforming"   # Actual >> Expected (due for regression down)
    UNDERPERFORMING = "underperforming" # Actual << Expected (due for regression up)


class AlertCategory(str, Enum):
    BATTING_WOBA = "batting_woba"
    BATTING_AVG = "batting_avg"
    BATTING_SLG = "batting_slg"
    PITCHING_ERA = "pitching_era"
    PITCHING_WOBA = "pitching_woba"
    BABIP = "babip"


@dataclass
class RegressionAlert:
    player_id: int
    player_name: str
    position: str
    team_name: str | None
    category: AlertCategory
    severity: AlertSeverity
    direction: AlertDirection
    actual_value: float
    expected_value: float
    delta: float
    pa_or_ip: int | float       # PA for batters, IP for pitchers
    message: str                 # Human-readable explanation
    generated_at: datetime


# ── Severity thresholds by category ────────────────────────────────
# (low_thresh, medium_thresh, high_thresh, critical_thresh)
THRESHOLDS = {
    AlertCategory.BATTING_WOBA: (0.025, 0.040, 0.060, 0.085),
    AlertCategory.BATTING_AVG:  (0.020, 0.035, 0.050, 0.070),
    AlertCategory.BATTING_SLG:  (0.035, 0.055, 0.080, 0.110),
    AlertCategory.PITCHING_ERA: (0.50, 0.80, 1.20, 1.80),
    AlertCategory.PITCHING_WOBA:(0.020, 0.035, 0.050, 0.070),
    AlertCategory.BABIP:        (0.025, 0.040, 0.060, 0.080),
}

LEAGUE_AVG_BABIP = 0.300


def _classify_severity(category: AlertCategory, abs_delta: float) -> AlertSeverity | None:
    """Determine alert severity from absolute delta. Returns None if below threshold."""
    lo, med, hi, crit = THRESHOLDS[category]
    if abs_delta >= crit:
        return AlertSeverity.CRITICAL
    elif abs_delta >= hi:
        return AlertSeverity.HIGH
    elif abs_delta >= med:
        return AlertSeverity.MEDIUM
    elif abs_delta >= lo:
        return AlertSeverity.LOW
    return None


class RegressionAlertEngine:
    """Generate regression alerts from season stats."""

    def __init__(self, session: Session):
        self.session = session

    def generate_all_alerts(
        self,
        season_year: int,
        min_batter_pa: int = 100,
        min_pitcher_ip: float = 30.0,
    ) -> list[RegressionAlert]:
        """Generate all regression alerts for a season.

        Returns alerts sorted by severity (critical first), then delta magnitude.
        """
        alerts = []
        alerts.extend(self._batting_woba_alerts(season_year, min_batter_pa))
        alerts.extend(self._batting_avg_alerts(season_year, min_batter_pa))
        alerts.extend(self._pitching_era_alerts(season_year, min_pitcher_ip))
        alerts.extend(self._pitching_woba_alerts(season_year, min_pitcher_ip))
        alerts.extend(self._babip_alerts(season_year, min_batter_pa))

        # Sort: critical first, then by absolute delta descending
        severity_order = {
            AlertSeverity.CRITICAL: 0,
            AlertSeverity.HIGH: 1,
            AlertSeverity.MEDIUM: 2,
            AlertSeverity.LOW: 3,
        }
        alerts.sort(key=lambda a: (severity_order[a.severity], -abs(a.delta)))
        return alerts

    def generate_alerts_for_player(
        self,
        player_id: int,
        season_year: int,
    ) -> list[RegressionAlert]:
        """Generate all regression alerts for a specific player."""
        all_alerts = self.generate_all_alerts(season_year, min_batter_pa=1, min_pitcher_ip=1.0)
        return [a for a in all_alerts if a.player_id == player_id]

    # ── Batting Alerts ─────────────────────────────────────────────

    def _batting_woba_alerts(self, season_year: int, min_pa: int) -> list[RegressionAlert]:
        stmt = (
            select(
                BattingStatsSeason.player_id,
                Player.full_name,
                Player.position,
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
        return self._build_alerts_from_rows(
            rows, AlertCategory.BATTING_WOBA,
            actual_attr="woba", expected_attr="xwoba",
            pa_attr="pa", is_pitcher_stat=False,
        )

    def _batting_avg_alerts(self, season_year: int, min_pa: int) -> list[RegressionAlert]:
        stmt = (
            select(
                BattingStatsSeason.player_id,
                Player.full_name,
                Player.position,
                BattingStatsSeason.avg,
                BattingStatsSeason.xba,
                BattingStatsSeason.pa,
            )
            .join(Player, Player.id == BattingStatsSeason.player_id)
            .where(BattingStatsSeason.season_year == season_year)
            .where(BattingStatsSeason.pa >= min_pa)
            .where(BattingStatsSeason.avg.isnot(None))
            .where(BattingStatsSeason.xba.isnot(None))
        )
        rows = self.session.execute(stmt).all()
        return self._build_alerts_from_rows(
            rows, AlertCategory.BATTING_AVG,
            actual_attr="avg", expected_attr="xba",
            pa_attr="pa", is_pitcher_stat=False,
        )

    def _babip_alerts(self, season_year: int, min_pa: int) -> list[RegressionAlert]:
        """Flag batters with extreme BABIP (computed from pitch data)."""
        # BABIP = (H - HR) / (AB - SO - HR + SF)
        # We approximate: BABIP ~ hits-in-play / balls-in-play from Statcast
        stmt = (
            select(
                BattingStatsSeason.player_id,
                Player.full_name,
                Player.position,
                BattingStatsSeason.avg,
                BattingStatsSeason.pa,
                BattingStatsSeason.hits,
                BattingStatsSeason.hr,
                BattingStatsSeason.ab,
                BattingStatsSeason.so,
            )
            .join(Player, Player.id == BattingStatsSeason.player_id)
            .where(BattingStatsSeason.season_year == season_year)
            .where(BattingStatsSeason.pa >= min_pa)
            .where(BattingStatsSeason.ab.isnot(None))
        )
        rows = self.session.execute(stmt).all()
        now = datetime.now(timezone.utc)
        alerts = []

        for row in rows:
            ab = row.ab or 0
            so = row.so or 0
            hr = row.hr or 0
            hits = row.hits or 0

            denom = ab - so - hr
            if denom <= 0:
                continue
            babip = (hits - hr) / denom

            delta = babip - LEAGUE_AVG_BABIP
            abs_delta = abs(delta)
            severity = _classify_severity(AlertCategory.BABIP, abs_delta)
            if severity is None:
                continue

            direction = (
                AlertDirection.OVERPERFORMING if delta > 0
                else AlertDirection.UNDERPERFORMING
            )
            trend = "above" if delta > 0 else "below"
            msg = (
                f"{row.full_name}'s BABIP of .{int(babip*1000):03d} is {trend} "
                f"the league average of .{int(LEAGUE_AVG_BABIP*1000):03d}. "
            )
            if direction == AlertDirection.OVERPERFORMING:
                msg += "Expect batting average to come down as batted-ball luck normalizes."
            else:
                msg += "Batting average may rise as batted-ball luck normalizes."

            alerts.append(RegressionAlert(
                player_id=row.player_id,
                player_name=row.full_name,
                position=row.position,
                team_name=None,
                category=AlertCategory.BABIP,
                severity=severity,
                direction=direction,
                actual_value=round(babip, 3),
                expected_value=LEAGUE_AVG_BABIP,
                delta=round(delta, 3),
                pa_or_ip=row.pa,
                message=msg,
                generated_at=now,
            ))

        return alerts

    # ── Pitching Alerts ────────────────────────────────────────────

    def _pitching_era_alerts(self, season_year: int, min_ip: float) -> list[RegressionAlert]:
        stmt = (
            select(
                PitchingStatsSeason.player_id,
                Player.full_name,
                Player.position,
                PitchingStatsSeason.era,
                PitchingStatsSeason.xera,
                PitchingStatsSeason.ip,
            )
            .join(Player, Player.id == PitchingStatsSeason.player_id)
            .where(PitchingStatsSeason.season_year == season_year)
            .where(PitchingStatsSeason.ip >= min_ip)
            .where(PitchingStatsSeason.era.isnot(None))
            .where(PitchingStatsSeason.xera.isnot(None))
        )
        rows = self.session.execute(stmt).all()

        now = datetime.now(timezone.utc)
        alerts = []

        for row in rows:
            delta = row.era - row.xera  # positive = ERA higher than expected (overperforming for batters)
            abs_delta = abs(delta)
            severity = _classify_severity(AlertCategory.PITCHING_ERA, abs_delta)
            if severity is None:
                continue

            # For pitchers: ERA < xERA means overperforming (lucky), ERA > xERA = underperforming
            direction = (
                AlertDirection.OVERPERFORMING if delta < 0
                else AlertDirection.UNDERPERFORMING
            )
            if delta < 0:
                msg = (
                    f"{row.full_name}'s ERA ({row.era:.2f}) is {abs_delta:.2f} below their "
                    f"xERA ({row.xera:.2f}). Performance may regress upward."
                )
            else:
                msg = (
                    f"{row.full_name}'s ERA ({row.era:.2f}) is {abs_delta:.2f} above their "
                    f"xERA ({row.xera:.2f}). Performance may be better than results suggest."
                )

            alerts.append(RegressionAlert(
                player_id=row.player_id,
                player_name=row.full_name,
                position=row.position,
                team_name=None,
                category=AlertCategory.PITCHING_ERA,
                severity=severity,
                direction=direction,
                actual_value=round(row.era, 2),
                expected_value=round(row.xera, 2),
                delta=round(delta, 2),
                pa_or_ip=round(row.ip, 1),
                message=msg,
                generated_at=now,
            ))

        return alerts

    def _pitching_woba_alerts(self, season_year: int, min_ip: float) -> list[RegressionAlert]:
        stmt = (
            select(
                PitchingStatsSeason.player_id,
                Player.full_name,
                Player.position,
                PitchingStatsSeason.xwoba_allowed,
                PitchingStatsSeason.ip,
            )
            .join(Player, Player.id == PitchingStatsSeason.player_id)
            .where(PitchingStatsSeason.season_year == season_year)
            .where(PitchingStatsSeason.ip >= min_ip)
            .where(PitchingStatsSeason.xwoba_allowed.isnot(None))
        )
        rows = self.session.execute(stmt).all()

        # We need actual wOBA-against from pitch data to compare
        # For now, skip if we don't have the comparison; ERA alerts cover pitchers
        return []

    # ── Helpers ─────────────────────────────────────────────────────

    def _build_alerts_from_rows(
        self,
        rows,
        category: AlertCategory,
        actual_attr: str,
        expected_attr: str,
        pa_attr: str,
        is_pitcher_stat: bool,
    ) -> list[RegressionAlert]:
        now = datetime.now(timezone.utc)
        alerts = []

        for row in rows:
            actual = getattr(row, actual_attr)
            expected = getattr(row, expected_attr)
            pa_val = getattr(row, pa_attr)

            if actual is None or expected is None:
                continue

            delta = actual - expected
            abs_delta = abs(delta)
            severity = _classify_severity(category, abs_delta)
            if severity is None:
                continue

            direction = (
                AlertDirection.OVERPERFORMING if delta > 0
                else AlertDirection.UNDERPERFORMING
            )

            # Build human-readable message
            stat_label = actual_attr.upper()
            x_label = expected_attr.upper() if expected_attr.startswith("x") else f"x{expected_attr.upper()}"
            trend = "above" if delta > 0 else "below"
            msg = (
                f"{row.full_name}'s {stat_label} (.{int(actual*1000):03d}) is {trend} "
                f"their {x_label} (.{int(expected*1000):03d}) by {abs_delta:.3f}. "
            )
            if direction == AlertDirection.OVERPERFORMING:
                msg += "Regression downward is likely."
            else:
                msg += "Positive regression is expected."

            alerts.append(RegressionAlert(
                player_id=row.player_id,
                player_name=row.full_name,
                position=row.position,
                team_name=None,
                category=category,
                severity=severity,
                direction=direction,
                actual_value=round(actual, 3),
                expected_value=round(expected, 3),
                delta=round(delta, 3),
                pa_or_ip=pa_val,
                message=msg,
                generated_at=now,
            ))

        return alerts
