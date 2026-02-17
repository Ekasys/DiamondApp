"""Database engine factories.

Both sync and async engines are created lazily on first use so that:
- CLI scripts don't crash when ``asyncpg`` is not installed.
- Local development without ``psycopg2`` can still import the module
  (the error surfaces only when the engine is actually used).
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from src.config import settings

# ---------------------------------------------------------------------------
# Sync engine (Celery workers, scripts, backfill)
# ---------------------------------------------------------------------------
_sync_engine = None
_SyncSessionLocal = None


def _init_sync():
    global _sync_engine, _SyncSessionLocal
    if _sync_engine is None:
        _sync_engine = create_engine(
            settings.database_url_sync,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            echo=settings.debug,
        )
        _SyncSessionLocal = sessionmaker(bind=_sync_engine)


class _SyncSessionProxy:
    """Callable proxy that lazily initialises the sync engine.

    Supports both ``SyncSessionLocal()`` and
    ``with SyncSessionLocal() as session:`` patterns.
    """

    def __call__(self) -> Session:
        _init_sync()
        return _SyncSessionLocal()

    def __getattr__(self, name):
        _init_sync()
        return getattr(_SyncSessionLocal, name)


SyncSessionLocal = _SyncSessionProxy()


def get_sync_engine():
    """Return the sync engine (creating it if needed)."""
    _init_sync()
    return _sync_engine


# ---------------------------------------------------------------------------
# Async engine (FastAPI) — created lazily so that CLI scripts and Celery
# workers don't need asyncpg installed.
# ---------------------------------------------------------------------------
_async_engine = None
_AsyncSessionLocal = None


def _init_async():
    global _async_engine, _AsyncSessionLocal
    if _async_engine is None:
        from sqlalchemy.ext.asyncio import (
            AsyncSession,
            async_sessionmaker,
            create_async_engine,
        )

        _async_engine = create_async_engine(
            settings.database_url,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            echo=settings.debug,
        )
        _AsyncSessionLocal = async_sessionmaker(
            _async_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )


class _AsyncEngineProxy:
    """Proxy so existing code using ``async_engine`` keeps working."""

    def __getattr__(self, name):
        _init_async()
        return getattr(_async_engine, name)


async_engine = _AsyncEngineProxy()


def AsyncSessionLocal():
    _init_async()
    return _AsyncSessionLocal()


async def get_async_session():
    _init_async()
    async with _AsyncSessionLocal() as session:
        yield session
