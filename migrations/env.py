import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

# ---------------------------------------------------------------------------
# Ensure the project root is on sys.path so ``src`` is importable when
# running Alembic from the CLI locally (outside Docker).
# ---------------------------------------------------------------------------
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.config import settings  # noqa: E402
from src.db.base import Base  # noqa: E402
from src.db.models import (  # noqa: E402, F401 – import all models so Base.metadata is populated
    Game,
    Pitch,
    PitcherBatterMatchup,
    Player,
    PlayerProjection,
    Prediction,
    BattingStatsSeason,
    PitchingStatsSeason,
    Team,
    TeamDailyStats,
    WinExpectancyMatrix,
)

# Also import BackfillLog so its table is registered with Base.metadata
from src.db.models.backfill_log import BackfillLog  # noqa: E402, F401

config = context.config

# ---------------------------------------------------------------------------
# Build a *sync* database URL so we can run migrations with psycopg2 (the
# standard sync driver) instead of requiring asyncpg.
# ---------------------------------------------------------------------------
_db_url = settings.database_url
# Replace async drivers with sync equivalents
_db_url = _db_url.replace("postgresql+asyncpg://", "postgresql+psycopg2://")
_db_url = _db_url.replace("postgresql+aiopg://", "postgresql+psycopg2://")
config.set_main_option("sqlalchemy.url", _db_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(
        config.get_main_option("sqlalchemy.url"),
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        do_run_migrations(connection)
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
