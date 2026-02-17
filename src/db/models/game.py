from datetime import date

from sqlalchemy import BigInteger, Date, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base


class Game(Base):
    __tablename__ = "games"

    mlb_game_pk: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    season_year: Mapped[int] = mapped_column(Integer, nullable=False)
    game_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    game_type: Mapped[str] = mapped_column(
        String(1), nullable=False, default="R"
    )  # R=regular, P=postseason

    home_team_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("teams.id"), nullable=False
    )
    away_team_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("teams.id"), nullable=False
    )
    venue_name: Mapped[str | None] = mapped_column(String(100), nullable=True)

    home_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    away_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="scheduled"
    )  # scheduled, in_progress, final

    home_starter_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("players.id"), nullable=True
    )
    away_starter_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("players.id"), nullable=True
    )
    winning_pitcher_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("players.id"), nullable=True
    )
    losing_pitcher_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("players.id"), nullable=True
    )
    save_pitcher_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("players.id"), nullable=True
    )

    home_win_probability_pre: Mapped[float | None] = mapped_column(Float, nullable=True)

    home_team = relationship("Team", back_populates="home_games", foreign_keys=[home_team_id])
    away_team = relationship("Team", back_populates="away_games", foreign_keys=[away_team_id])
    home_starter = relationship("Player", foreign_keys=[home_starter_id])
    away_starter = relationship("Player", foreign_keys=[away_starter_id])
    predictions = relationship("Prediction", back_populates="game")
