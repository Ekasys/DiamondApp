"""Initial schema - all tables

Revision ID: 001_initial
Revises:
Create Date: 2026-02-16
"""

from alembic import op
import sqlalchemy as sa

revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- teams ---
    op.create_table(
        "teams",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("mlb_id", sa.Integer, unique=True, nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("abbreviation", sa.String(10), nullable=False),
        sa.Column("league", sa.String(2), nullable=False),
        sa.Column("division", sa.String(10), nullable=False),
        sa.Column("ballpark_name", sa.String(100), nullable=True),
        sa.Column("is_active", sa.Boolean, default=True),
    )

    # --- players ---
    op.create_table(
        "players",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("mlb_id", sa.Integer, unique=True, nullable=False),
        sa.Column("bbref_id", sa.String(20), nullable=True),
        sa.Column("fangraphs_id", sa.Integer, nullable=True),
        sa.Column("full_name", sa.String(100), nullable=False),
        sa.Column("position", sa.String(10), nullable=False),
        sa.Column("bats", sa.String(1), nullable=True),
        sa.Column("throws", sa.String(1), nullable=True),
        sa.Column("birth_date", sa.Date, nullable=True),
        sa.Column("team_id", sa.BigInteger, sa.ForeignKey("teams.id"), nullable=True),
        sa.Column("is_active", sa.Boolean, default=True),
    )

    # --- games ---
    op.create_table(
        "games",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("mlb_game_pk", sa.Integer, unique=True, nullable=False),
        sa.Column("season_year", sa.Integer, nullable=False),
        sa.Column("game_date", sa.Date, nullable=False, index=True),
        sa.Column("game_type", sa.String(1), nullable=False, server_default="R"),
        sa.Column("home_team_id", sa.BigInteger, sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("away_team_id", sa.BigInteger, sa.ForeignKey("teams.id"), nullable=False),
        sa.Column("venue_name", sa.String(100), nullable=True),
        sa.Column("home_score", sa.Integer, nullable=True),
        sa.Column("away_score", sa.Integer, nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="scheduled"),
        sa.Column("home_starter_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=True),
        sa.Column("away_starter_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=True),
        sa.Column("winning_pitcher_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=True),
        sa.Column("losing_pitcher_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=True),
        sa.Column("save_pitcher_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=True),
        sa.Column("home_win_probability_pre", sa.Float, nullable=True),
    )

    # --- pitches ---
    op.create_table(
        "pitches",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("game_id", sa.BigInteger, sa.ForeignKey("games.id"), nullable=False),
        sa.Column("pitcher_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=False),
        sa.Column("batter_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=False),
        sa.Column("inning", sa.Integer, nullable=False),
        sa.Column("top_bottom", sa.String(3), nullable=False),
        sa.Column("at_bat_number", sa.Integer, nullable=False),
        sa.Column("pitch_number", sa.Integer, nullable=False),
        sa.Column("pitch_type", sa.String(5), nullable=True),
        sa.Column("release_speed", sa.Float, nullable=True),
        sa.Column("release_spin_rate", sa.Float, nullable=True),
        sa.Column("pfx_x", sa.Float, nullable=True),
        sa.Column("pfx_z", sa.Float, nullable=True),
        sa.Column("plate_x", sa.Float, nullable=True),
        sa.Column("plate_z", sa.Float, nullable=True),
        sa.Column("launch_speed", sa.Float, nullable=True),
        sa.Column("launch_angle", sa.Float, nullable=True),
        sa.Column("hit_distance", sa.Float, nullable=True),
        sa.Column("events", sa.String(50), nullable=True),
        sa.Column("description", sa.String(100), nullable=True),
        sa.Column("zone", sa.Integer, nullable=True),
        sa.Column("stand", sa.String(1), nullable=True),
        sa.Column("p_throws", sa.String(1), nullable=True),
        sa.Column("estimated_ba", sa.Float, nullable=True),
        sa.Column("estimated_woba", sa.Float, nullable=True),
        sa.Column("woba_value", sa.Float, nullable=True),
        sa.Column("woba_denom", sa.Integer, nullable=True),
        sa.Column("game_date", sa.Date, nullable=False, index=True),
        sa.Column("season_year", sa.Integer, nullable=False, index=True),
        sa.Column("is_barrel", sa.Boolean, nullable=True),
    )

    # --- batting_stats_season ---
    op.create_table(
        "batting_stats_season",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("player_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=False, index=True),
        sa.Column("season_year", sa.Integer, nullable=False, index=True),
        sa.Column("games", sa.Integer, default=0),
        sa.Column("pa", sa.Integer, default=0),
        sa.Column("ab", sa.Integer, default=0),
        sa.Column("hits", sa.Integer, default=0),
        sa.Column("doubles", sa.Integer, default=0),
        sa.Column("triples", sa.Integer, default=0),
        sa.Column("hr", sa.Integer, default=0),
        sa.Column("rbi", sa.Integer, default=0),
        sa.Column("bb", sa.Integer, default=0),
        sa.Column("so", sa.Integer, default=0),
        sa.Column("sb", sa.Integer, default=0),
        sa.Column("avg", sa.Float, nullable=True),
        sa.Column("obp", sa.Float, nullable=True),
        sa.Column("slg", sa.Float, nullable=True),
        sa.Column("ops", sa.Float, nullable=True),
        sa.Column("woba", sa.Float, nullable=True),
        sa.Column("wrc_plus", sa.Integer, nullable=True),
        sa.Column("xba", sa.Float, nullable=True),
        sa.Column("xslg", sa.Float, nullable=True),
        sa.Column("xwoba", sa.Float, nullable=True),
        sa.Column("barrel_pct", sa.Float, nullable=True),
        sa.Column("hard_hit_pct", sa.Float, nullable=True),
        sa.Column("sprint_speed", sa.Float, nullable=True),
        sa.Column("war", sa.Float, nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=True),
    )

    # --- pitching_stats_season ---
    op.create_table(
        "pitching_stats_season",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("player_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=False, index=True),
        sa.Column("season_year", sa.Integer, nullable=False, index=True),
        sa.Column("games", sa.Integer, default=0),
        sa.Column("gs", sa.Integer, default=0),
        sa.Column("ip", sa.Float, default=0.0),
        sa.Column("hits_allowed", sa.Integer, default=0),
        sa.Column("er", sa.Integer, default=0),
        sa.Column("bb", sa.Integer, default=0),
        sa.Column("so", sa.Integer, default=0),
        sa.Column("hr_allowed", sa.Integer, default=0),
        sa.Column("wins", sa.Integer, default=0),
        sa.Column("losses", sa.Integer, default=0),
        sa.Column("saves", sa.Integer, default=0),
        sa.Column("era", sa.Float, nullable=True),
        sa.Column("fip", sa.Float, nullable=True),
        sa.Column("xfip", sa.Float, nullable=True),
        sa.Column("whip", sa.Float, nullable=True),
        sa.Column("k_pct", sa.Float, nullable=True),
        sa.Column("bb_pct", sa.Float, nullable=True),
        sa.Column("xera", sa.Float, nullable=True),
        sa.Column("xwoba_allowed", sa.Float, nullable=True),
        sa.Column("barrel_pct_against", sa.Float, nullable=True),
        sa.Column("hard_hit_pct_against", sa.Float, nullable=True),
        sa.Column("groundball_pct", sa.Float, nullable=True),
        sa.Column("war", sa.Float, nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=True),
    )

    # --- pitcher_batter_matchups ---
    op.create_table(
        "pitcher_batter_matchups",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("pitcher_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=False, index=True),
        sa.Column("batter_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=False, index=True),
        sa.Column("season_year", sa.Integer, nullable=False),
        sa.Column("pa", sa.Integer, default=0),
        sa.Column("ab", sa.Integer, default=0),
        sa.Column("hits", sa.Integer, default=0),
        sa.Column("doubles", sa.Integer, default=0),
        sa.Column("triples", sa.Integer, default=0),
        sa.Column("hr", sa.Integer, default=0),
        sa.Column("bb", sa.Integer, default=0),
        sa.Column("so", sa.Integer, default=0),
        sa.Column("avg", sa.Float, nullable=True),
        sa.Column("obp", sa.Float, nullable=True),
        sa.Column("slg", sa.Float, nullable=True),
        sa.Column("woba", sa.Float, nullable=True),
        sa.Column("xwoba", sa.Float, nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=True),
    )

    # --- predictions ---
    op.create_table(
        "predictions",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("game_id", sa.BigInteger, sa.ForeignKey("games.id"), nullable=False, index=True),
        sa.Column("model_name", sa.String(50), nullable=False),
        sa.Column("model_version", sa.String(20), nullable=False),
        sa.Column("home_win_probability", sa.Float, nullable=False),
        sa.Column("predicted_total_runs", sa.Float, nullable=True),
        sa.Column("confidence_score", sa.Float, nullable=True),
        sa.Column("feature_snapshot", sa.JSON, nullable=True),
        sa.Column("predicted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actual_outcome", sa.String(10), nullable=True),
    )

    # --- player_projections ---
    op.create_table(
        "player_projections",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("player_id", sa.BigInteger, sa.ForeignKey("players.id"), nullable=False, index=True),
        sa.Column("season_year", sa.Integer, nullable=False),
        sa.Column("projection_date", sa.Date, nullable=False),
        sa.Column("model_name", sa.String(50), nullable=False),
        sa.Column("model_version", sa.String(20), nullable=False),
        sa.Column("projected_avg", sa.Float, nullable=True),
        sa.Column("projected_hr", sa.Integer, nullable=True),
        sa.Column("projected_rbi", sa.Integer, nullable=True),
        sa.Column("projected_era", sa.Float, nullable=True),
        sa.Column("projected_woba", sa.Float, nullable=True),
        sa.Column("projected_war", sa.Float, nullable=True),
        sa.Column("confidence_low", sa.JSON, nullable=True),
        sa.Column("confidence_high", sa.JSON, nullable=True),
        sa.Column("predicted_at", sa.DateTime(timezone=True), nullable=False),
    )

    # --- team_daily_stats ---
    op.create_table(
        "team_daily_stats",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("team_id", sa.BigInteger, sa.ForeignKey("teams.id"), nullable=False, index=True),
        sa.Column("game_date", sa.Date, nullable=False, index=True),
        sa.Column("wins_last_10", sa.Integer, default=0),
        sa.Column("losses_last_10", sa.Integer, default=0),
        sa.Column("home_record_wins", sa.Integer, default=0),
        sa.Column("home_record_losses", sa.Integer, default=0),
        sa.Column("away_record_wins", sa.Integer, default=0),
        sa.Column("away_record_losses", sa.Integer, default=0),
        sa.Column("division_wins", sa.Integer, default=0),
        sa.Column("division_losses", sa.Integer, default=0),
        sa.Column("run_diff_last_10", sa.Integer, default=0),
        sa.Column("avg_runs_scored_last_30", sa.Float, nullable=True),
        sa.Column("avg_runs_allowed_last_30", sa.Float, nullable=True),
        sa.Column("streak_type", sa.String(1), nullable=True),
        sa.Column("streak_count", sa.Integer, default=0),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=True),
    )

    # --- win_expectancy_matrix ---
    op.create_table(
        "win_expectancy_matrix",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("inning", sa.Integer, nullable=False),
        sa.Column("half", sa.String(3), nullable=False),
        sa.Column("outs", sa.Integer, nullable=False),
        sa.Column("runner_on_1b", sa.Boolean, nullable=False),
        sa.Column("runner_on_2b", sa.Boolean, nullable=False),
        sa.Column("runner_on_3b", sa.Boolean, nullable=False),
        sa.Column("run_differential", sa.Integer, nullable=False),
        sa.Column("win_probability", sa.Float, nullable=False),
        sa.Column("sample_size", sa.Integer, nullable=False),
        sa.Column("source_start_year", sa.Integer, nullable=False),
        sa.Column("source_end_year", sa.Integer, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("win_expectancy_matrix")
    op.drop_table("team_daily_stats")
    op.drop_table("player_projections")
    op.drop_table("predictions")
    op.drop_table("pitcher_batter_matchups")
    op.drop_table("pitching_stats_season")
    op.drop_table("batting_stats_season")
    op.drop_table("pitches")
    op.drop_table("games")
    op.drop_table("players")
    op.drop_table("teams")
