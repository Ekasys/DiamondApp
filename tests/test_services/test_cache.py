"""Tests for the Redis caching service."""

import pytest
import json
from datetime import date, datetime

from src.services.cache import CacheTTL, CacheEncoder, _make_key, _serialize_arg


class TestCacheTTL:
    """Test cache TTL constants have expected values."""

    def test_live_scores_ttl(self):
        assert CacheTTL.LIVE_SCORES == 30

    def test_game_schedule_ttl(self):
        assert CacheTTL.GAME_SCHEDULE == 300

    def test_predictions_ttl(self):
        assert CacheTTL.PREDICTIONS == 600

    def test_team_trends_ttl(self):
        assert CacheTTL.TEAM_TRENDS == 1800

    def test_season_stats_ttl(self):
        assert CacheTTL.SEASON_STATS == 3600

    def test_expected_stats_ttl(self):
        assert CacheTTL.EXPECTED_STATS == 3600

    def test_pitch_arsenal_ttl(self):
        assert CacheTTL.PITCH_ARSENAL == 3600

    def test_matchups_ttl(self):
        assert CacheTTL.MATCHUPS == 1800

    def test_regression_alerts_ttl(self):
        assert CacheTTL.REGRESSION_ALERTS == 3600

    def test_wpa_ttl(self):
        assert CacheTTL.WPA == 7200

    def test_player_profile_ttl(self):
        assert CacheTTL.PLAYER_PROFILE == 900

    def test_explainability_ttl(self):
        assert CacheTTL.EXPLAINABILITY == 1800


class TestCacheEncoder:
    """Test custom JSON encoder for cache serialization."""

    def test_encode_date(self):
        d = date(2024, 7, 15)
        result = json.dumps({"date": d}, cls=CacheEncoder)
        assert "2024-07-15" in result

    def test_encode_datetime(self):
        dt = datetime(2024, 7, 15, 12, 30, 0)
        result = json.dumps({"dt": dt}, cls=CacheEncoder)
        assert "2024-07-15" in result

    def test_encode_regular_types(self):
        result = json.dumps({"a": 1, "b": "hello", "c": True}, cls=CacheEncoder)
        parsed = json.loads(result)
        assert parsed["a"] == 1
        assert parsed["b"] == "hello"
        assert parsed["c"] is True

    def test_encode_nested_dict(self):
        result = json.dumps({"outer": {"inner": 42}}, cls=CacheEncoder)
        parsed = json.loads(result)
        assert parsed["outer"]["inner"] == 42

    def test_encode_list(self):
        result = json.dumps([1, 2, 3], cls=CacheEncoder)
        parsed = json.loads(result)
        assert parsed == [1, 2, 3]


class TestSerializeArg:
    """Test argument serialization for cache keys."""

    def test_serialize_date(self):
        result = _serialize_arg(date(2024, 7, 15))
        assert result == "2024-07-15"

    def test_serialize_datetime(self):
        result = _serialize_arg(datetime(2024, 7, 15, 12, 30))
        assert "2024-07-15" in result

    def test_serialize_int(self):
        result = _serialize_arg(42)
        assert result == "42"

    def test_serialize_string(self):
        result = _serialize_arg("hello")
        assert result == "hello"

    def test_serialize_list(self):
        result = _serialize_arg([1, 2, 3])
        assert result == "1,2,3"

    def test_serialize_tuple(self):
        result = _serialize_arg((10, 20))
        assert result == "10,20"


class TestMakeKey:
    """Test cache key generation."""

    def test_basic_key(self):
        key = _make_key("test_ns", 1, 2)
        assert key.startswith("sportsapp:test_ns:")

    def test_key_with_kwargs(self):
        key = _make_key("ns", season=2024)
        assert "sportsapp:ns:" in key
        assert "season=2024" in key

    def test_different_args_produce_different_keys(self):
        key1 = _make_key("ns", 1)
        key2 = _make_key("ns", 2)
        assert key1 != key2

    def test_same_args_produce_same_key(self):
        key1 = _make_key("ns", 1, season=2024)
        key2 = _make_key("ns", 1, season=2024)
        assert key1 == key2

    def test_different_namespaces_produce_different_keys(self):
        key1 = _make_key("alpha", 1)
        key2 = _make_key("beta", 1)
        assert key1 != key2

    def test_long_key_is_hashed(self):
        """Keys over 200 chars get hashed for Redis efficiency."""
        long_arg = "x" * 300
        key = _make_key("ns", long_arg)
        assert len(key) < 200
        assert key.startswith("sportsapp:ns:")
