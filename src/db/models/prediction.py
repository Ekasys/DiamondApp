from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        UniqueConstraint("game_id", "model_name", name="uq_prediction_game_model"),
    )

    game_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("games.id"), nullable=False, index=True
    )
    model_name: Mapped[str] = mapped_column(String(50), nullable=False)
    model_version: Mapped[str] = mapped_column(String(20), nullable=False)

    home_win_probability: Mapped[float] = mapped_column(Float, nullable=False)
    predicted_total_runs: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    feature_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    predicted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actual_outcome: Mapped[str | None] = mapped_column(
        String(10), nullable=True
    )  # home_win, away_win, null if not yet played

    game = relationship("Game", back_populates="predictions")


class PlayerProjection(Base):
    __tablename__ = "player_projections"
    __table_args__ = (
        UniqueConstraint(
            "player_id", "season_year", "projection_date", "model_name",
            name="uq_projection_player_season_date_model",
        ),
    )

    player_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("players.id"), nullable=False, index=True
    )
    season_year: Mapped[int] = mapped_column(Integer, nullable=False)
    projection_date: Mapped[date] = mapped_column(Date, nullable=False)
    model_name: Mapped[str] = mapped_column(String(50), nullable=False)
    model_version: Mapped[str] = mapped_column(String(20), nullable=False)

    projected_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    projected_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    projected_rbi: Mapped[int | None] = mapped_column(Integer, nullable=True)
    projected_era: Mapped[float | None] = mapped_column(Float, nullable=True)
    projected_woba: Mapped[float | None] = mapped_column(Float, nullable=True)
    projected_war: Mapped[float | None] = mapped_column(Float, nullable=True)

    confidence_low: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    confidence_high: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    predicted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    player = relationship("Player", back_populates="projections")
