"""Add backfill_log table and unique constraints

Revision ID: 003_unique_backfill
Revises: 001_initial
Create Date: 2026-02-16

NOTE: Before running this migration, execute the one-time deduplication
script to remove any existing duplicate rows:

    python -m scripts.deduplicate_pitches

Attempting to add the unique constraints while duplicates exist will cause
the migration to fail with a UniqueViolation error.
"""

from alembic import op
import sqlalchemy as sa

revision = "003_unique_backfill"
down_revision = "001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- backfill_log table ---
    op.create_table(
        "backfill_log",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("step_name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="started"),
        sa.Column("rows_affected", sa.Integer, nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=True,
        ),
        sa.UniqueConstraint("step_name", name="uq_backfill_log_step_name"),
    )

    # --- unique constraints on existing tables ---
    op.create_unique_constraint(
        "uq_pitch_identity",
        "pitches",
        ["game_id", "pitcher_id", "batter_id", "at_bat_number", "pitch_number"],
    )

    op.create_unique_constraint(
        "uq_batting_player_season",
        "batting_stats_season",
        ["player_id", "season_year"],
    )

    op.create_unique_constraint(
        "uq_pitching_player_season",
        "pitching_stats_season",
        ["player_id", "season_year"],
    )

    op.create_unique_constraint(
        "uq_prediction_game_model",
        "predictions",
        ["game_id", "model_name"],
    )

    op.create_unique_constraint(
        "uq_projection_player_season_date_model",
        "player_projections",
        ["player_id", "season_year", "projection_date", "model_name"],
    )

    op.create_unique_constraint(
        "uq_team_daily_stats",
        "team_daily_stats",
        ["team_id", "game_date"],
    )


def downgrade() -> None:
    # --- drop unique constraints (reverse order) ---
    op.drop_constraint("uq_team_daily_stats", "team_daily_stats", type_="unique")
    op.drop_constraint(
        "uq_projection_player_season_date_model", "player_projections", type_="unique"
    )
    op.drop_constraint("uq_prediction_game_model", "predictions", type_="unique")
    op.drop_constraint(
        "uq_pitching_player_season", "pitching_stats_season", type_="unique"
    )
    op.drop_constraint(
        "uq_batting_player_season", "batting_stats_season", type_="unique"
    )
    op.drop_constraint("uq_pitch_identity", "pitches", type_="unique")

    # --- drop backfill_log table ---
    op.drop_table("backfill_log")
