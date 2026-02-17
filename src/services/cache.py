"""Redis caching layer for expensive analytics queries.

Provides a decorator-based caching mechanism for service functions.
Cache keys are auto-generated from function name + arguments.
TTLs are configurable per data type (scores change fast, stats change daily).
"""

import hashlib
import json
import logging
from datetime import date, datetime
from functools import wraps
from typing import Any

import redis.asyncio as aioredis

from src.config import settings

logger = logging.getLogger(__name__)

# ── Redis Connection ───────────────────────────────────────────────

_redis_pool: aioredis.Redis | None = None


async def get_redis() -> aioredis.Redis:
    """Get or create the async Redis connection pool."""
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = aioredis.from_url(
            settings.redis_url,
            decode_responses=True,
            max_connections=20,
        )
    return _redis_pool


async def close_redis():
    """Close the Redis pool on shutdown."""
    global _redis_pool
    if _redis_pool:
        await _redis_pool.close()
        _redis_pool = None


# ── TTL Presets (seconds) ──────────────────────────────────────────

class CacheTTL:
    """Cache TTL presets by data freshness requirements."""
    LIVE_SCORES = 30           # 30 seconds (in-game updates)
    GAME_SCHEDULE = 300        # 5 minutes (schedule doesn't change often)
    PREDICTIONS = 600          # 10 minutes
    TEAM_TRENDS = 1800         # 30 minutes
    SEASON_STATS = 3600        # 1 hour
    EXPECTED_STATS = 3600      # 1 hour
    PITCH_ARSENAL = 3600       # 1 hour
    MATCHUPS = 1800            # 30 minutes
    REGRESSION_ALERTS = 3600   # 1 hour
    EXPLAINABILITY = 1800      # 30 minutes
    PLAYER_PROFILE = 900       # 15 minutes
    WPA = 7200                 # 2 hours (historical, rarely changes)
    DEFAULT = settings.cache_ttl_seconds


# ── Key Generation ─────────────────────────────────────────────────

CACHE_PREFIX = "sportsapp"


def _make_key(namespace: str, *args, **kwargs) -> str:
    """Generate a deterministic cache key from namespace and arguments."""
    parts = [CACHE_PREFIX, namespace]

    for arg in args:
        parts.append(_serialize_arg(arg))

    for k, v in sorted(kwargs.items()):
        parts.append(f"{k}={_serialize_arg(v)}")

    raw_key = ":".join(parts)

    # Hash if too long (Redis keys should be < 512 bytes ideally)
    if len(raw_key) > 200:
        key_hash = hashlib.md5(raw_key.encode()).hexdigest()[:12]
        return f"{CACHE_PREFIX}:{namespace}:{key_hash}"

    return raw_key


def _serialize_arg(val: Any) -> str:
    """Convert an argument to a string for cache key construction."""
    if isinstance(val, date):
        return val.isoformat()
    if isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, (list, tuple)):
        return ",".join(str(v) for v in val)
    return str(val)


# ── JSON Serialization ────────────────────────────────────────────

class CacheEncoder(json.JSONEncoder):
    """JSON encoder that handles dates and other custom types."""
    def default(self, obj):
        if isinstance(obj, (date, datetime)):
            return obj.isoformat()
        if hasattr(obj, "__dict__"):
            return obj.__dict__
        return super().default(obj)


def _serialize(data: Any) -> str:
    """Serialize data for Redis storage."""
    return json.dumps(data, cls=CacheEncoder)


def _deserialize(raw: str | None) -> Any:
    """Deserialize data from Redis."""
    if raw is None:
        return None
    return json.loads(raw)


# ── Core Cache Operations ─────────────────────────────────────────

async def cache_get(key: str) -> Any:
    """Get a value from cache. Returns None on miss or error."""
    try:
        r = await get_redis()
        raw = await r.get(key)
        if raw is not None:
            logger.debug("Cache HIT: %s", key)
            return _deserialize(raw)
        logger.debug("Cache MISS: %s", key)
        return None
    except Exception as e:
        logger.warning("Cache get error for %s: %s", key, e)
        return None


async def cache_set(key: str, data: Any, ttl: int = CacheTTL.DEFAULT) -> None:
    """Set a value in cache with TTL."""
    try:
        r = await get_redis()
        await r.setex(key, ttl, _serialize(data))
        logger.debug("Cache SET: %s (ttl=%ds)", key, ttl)
    except Exception as e:
        logger.warning("Cache set error for %s: %s", key, e)


async def cache_delete(key: str) -> None:
    """Delete a specific cache key."""
    try:
        r = await get_redis()
        await r.delete(key)
    except Exception as e:
        logger.warning("Cache delete error for %s: %s", key, e)


async def cache_clear_namespace(namespace: str) -> int:
    """Clear all cache keys in a namespace. Returns count deleted."""
    try:
        r = await get_redis()
        pattern = f"{CACHE_PREFIX}:{namespace}:*"
        keys = []
        async for key in r.scan_iter(match=pattern, count=100):
            keys.append(key)
        if keys:
            await r.delete(*keys)
        logger.info("Cleared %d keys in namespace '%s'", len(keys), namespace)
        return len(keys)
    except Exception as e:
        logger.warning("Cache clear error for namespace %s: %s", namespace, e)
        return 0


async def cache_stats() -> dict:
    """Get cache statistics."""
    try:
        r = await get_redis()
        info = await r.info("memory")
        keyspace = await r.info("keyspace")
        db_info = keyspace.get("db0", {})

        # Count our keys by namespace
        namespaces = {}
        async for key in r.scan_iter(match=f"{CACHE_PREFIX}:*", count=100):
            parts = key.split(":")
            if len(parts) >= 2:
                ns = parts[1]
                namespaces[ns] = namespaces.get(ns, 0) + 1

        return {
            "used_memory_human": info.get("used_memory_human", "unknown"),
            "total_keys": db_info.get("keys", 0) if isinstance(db_info, dict) else 0,
            "sportsapp_keys_by_namespace": namespaces,
        }
    except Exception as e:
        return {"error": str(e)}


# ── Decorator ──────────────────────────────────────────────────────

def cached(namespace: str, ttl: int = CacheTTL.DEFAULT):
    """Decorator to cache async function results in Redis.

    Usage:
        @cached("team_trends", ttl=CacheTTL.TEAM_TRENDS)
        async def get_all_team_trends(db, as_of_date):
            ...

    The `db` (AsyncSession) argument is automatically excluded from
    the cache key since it's not serializable and not relevant to
    cache identity.
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Build cache key, excluding db session args
            cache_args = []
            cache_kwargs = {}
            for i, arg in enumerate(args):
                if hasattr(arg, "execute"):  # SQLAlchemy session
                    continue
                cache_args.append(arg)
            for k, v in kwargs.items():
                if k == "db":
                    continue
                cache_kwargs[k] = v

            key = _make_key(namespace, *cache_args, **cache_kwargs)

            # Try cache first
            cached_result = await cache_get(key)
            if cached_result is not None:
                return cached_result

            # Compute and cache
            result = await func(*args, **kwargs)
            await cache_set(key, result, ttl)
            return result

        # Expose cache key builder for manual invalidation
        wrapper.cache_namespace = namespace
        return wrapper

    return decorator
