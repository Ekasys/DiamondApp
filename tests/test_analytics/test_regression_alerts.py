"""Tests for the RegressionAlertEngine and severity classification."""

import pytest
from unittest.mock import MagicMock

from src.analytics.regression_alerts import (
    AlertCategory,
    AlertDirection,
    AlertSeverity,
    RegressionAlertEngine,
    THRESHOLDS,
    _classify_severity,
)


@pytest.fixture
def mock_session():
    """Provide a mock sync Session for the engine."""
    return MagicMock()


@pytest.fixture
def engine(mock_session):
    """Create a RegressionAlertEngine with mocked session."""
    return RegressionAlertEngine(mock_session)


class TestAlertEnums:
    """Test alert enumeration values."""

    def test_severity_values(self):
        assert AlertSeverity.LOW == "low"
        assert AlertSeverity.MEDIUM == "medium"
        assert AlertSeverity.HIGH == "high"
        assert AlertSeverity.CRITICAL == "critical"

    def test_direction_values(self):
        assert AlertDirection.OVERPERFORMING == "overperforming"
        assert AlertDirection.UNDERPERFORMING == "underperforming"

    def test_category_values(self):
        assert AlertCategory.BATTING_WOBA == "batting_woba"
        assert AlertCategory.BATTING_AVG == "batting_avg"
        assert AlertCategory.BATTING_SLG == "batting_slg"
        assert AlertCategory.PITCHING_ERA == "pitching_era"
        assert AlertCategory.PITCHING_WOBA == "pitching_woba"
        assert AlertCategory.BABIP == "babip"


class TestSeverityThresholds:
    """Test that severity thresholds are defined for all categories."""

    def test_all_categories_have_thresholds(self):
        for category in AlertCategory:
            assert category in THRESHOLDS, f"Missing thresholds for {category}"

    def test_thresholds_are_four_tuples(self):
        for category, thresholds in THRESHOLDS.items():
            assert len(thresholds) == 4, f"Expected 4 thresholds for {category}"

    def test_thresholds_are_ascending(self):
        for category, (lo, med, hi, crit) in THRESHOLDS.items():
            assert lo < med < hi < crit, (
                f"Thresholds for {category} are not ascending: {lo}, {med}, {hi}, {crit}"
            )


class TestClassifySeverity:
    """Test the _classify_severity function."""

    def test_below_threshold_returns_none(self):
        """Delta below the lowest threshold returns None (no alert)."""
        result = _classify_severity(AlertCategory.BATTING_WOBA, 0.001)
        assert result is None

    def test_low_severity(self):
        """Delta at the low threshold returns LOW severity."""
        lo = THRESHOLDS[AlertCategory.BATTING_WOBA][0]
        result = _classify_severity(AlertCategory.BATTING_WOBA, lo)
        assert result == AlertSeverity.LOW

    def test_medium_severity(self):
        """Delta at the medium threshold returns MEDIUM severity."""
        med = THRESHOLDS[AlertCategory.BATTING_WOBA][1]
        result = _classify_severity(AlertCategory.BATTING_WOBA, med)
        assert result == AlertSeverity.MEDIUM

    def test_high_severity(self):
        """Delta at the high threshold returns HIGH severity."""
        hi = THRESHOLDS[AlertCategory.BATTING_WOBA][2]
        result = _classify_severity(AlertCategory.BATTING_WOBA, hi)
        assert result == AlertSeverity.HIGH

    def test_critical_severity(self):
        """Delta at the critical threshold returns CRITICAL severity."""
        crit = THRESHOLDS[AlertCategory.BATTING_WOBA][3]
        result = _classify_severity(AlertCategory.BATTING_WOBA, crit)
        assert result == AlertSeverity.CRITICAL

    def test_pitching_era_thresholds(self):
        """Pitching ERA uses larger thresholds than batting stats."""
        # ERA threshold low is 0.50, batting_woba low is 0.025
        assert THRESHOLDS[AlertCategory.PITCHING_ERA][0] > THRESHOLDS[AlertCategory.BATTING_WOBA][0]


class TestRegressionAlertEngine:
    """Test RegressionAlertEngine initialization and structure."""

    def test_engine_instantiates(self, engine):
        """Engine should instantiate without errors."""
        assert engine is not None

    def test_engine_has_session(self, engine, mock_session):
        """Engine stores the session reference."""
        assert engine.session is mock_session

    def test_generate_all_alerts_with_no_data(self, engine, mock_session):
        """generate_all_alerts returns empty list when DB returns no rows."""
        mock_result = MagicMock()
        mock_result.all.return_value = []
        mock_session.execute.return_value = mock_result

        alerts = engine.generate_all_alerts(2024, min_batter_pa=100, min_pitcher_ip=30.0)
        assert isinstance(alerts, list)
        assert len(alerts) == 0

    def test_generate_alerts_for_player_with_no_data(self, engine, mock_session):
        """generate_alerts_for_player returns empty for nonexistent player."""
        mock_result = MagicMock()
        mock_result.all.return_value = []
        mock_session.execute.return_value = mock_result

        alerts = engine.generate_alerts_for_player(999, 2024)
        assert isinstance(alerts, list)
        assert len(alerts) == 0
