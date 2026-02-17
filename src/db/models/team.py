from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base


class Team(Base):
    __tablename__ = "teams"

    mlb_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    abbreviation: Mapped[str] = mapped_column(String(10), nullable=False)
    league: Mapped[str] = mapped_column(String(2), nullable=False)  # AL or NL
    division: Mapped[str] = mapped_column(String(10), nullable=False)  # East, Central, West
    ballpark_name: Mapped[str] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    players = relationship("Player", back_populates="team")
    home_games = relationship("Game", back_populates="home_team", foreign_keys="Game.home_team_id")
    away_games = relationship("Game", back_populates="away_team", foreign_keys="Game.away_team_id")
    daily_stats = relationship("TeamDailyStats", back_populates="team")
