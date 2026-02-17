from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base


class TeamDailyStats(Base):
    __tablename__ = "team_daily_stats"
    __table_args__ = (
        UniqueConstraint("team_id", "game_date", name="uq_team_daily_stats"),
    )

    team_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("teams.id"), nullable=False, index=True
    )
    game_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    wins_last_10: Mapped[int] = mapped_column(Integer, default=0)
    losses_last_10: Mapped[int] = mapped_column(Integer, default=0)
    home_record_wins: Mapped[int] = mapped_column(Integer, default=0)
    home_record_losses: Mapped[int] = mapped_column(Integer, default=0)
    away_record_wins: Mapped[int] = mapped_column(Integer, default=0)
    away_record_losses: Mapped[int] = mapped_column(Integer, default=0)
    division_wins: Mapped[int] = mapped_column(Integer, default=0)
    division_losses: Mapped[int] = mapped_column(Integer, default=0)

    run_diff_last_10: Mapped[int] = mapped_column(Integer, default=0)
    avg_runs_scored_last_30: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_runs_allowed_last_30: Mapped[float | None] = mapped_column(Float, nullable=True)

    streak_type: Mapped[str | None] = mapped_column(String(1), nullable=True)  # W or L
    streak_count: Mapped[int] = mapped_column(Integer, default=0)

    computed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    team = relationship("Team", back_populates="daily_stats")
