from datetime import date

from sqlalchemy import BigInteger, Boolean, Date, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base


class Player(Base):
    __tablename__ = "players"

    mlb_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    bbref_id: Mapped[str | None] = mapped_column(String(20), nullable=True)
    fangraphs_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    position: Mapped[str] = mapped_column(String(10), nullable=False)
    bats: Mapped[str] = mapped_column(String(1), nullable=True)  # L, R, S
    throws: Mapped[str] = mapped_column(String(1), nullable=True)  # L, R
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    team_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("teams.id"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    team = relationship("Team", back_populates="players")
    batting_stats = relationship(
        "BattingStatsSeason", back_populates="player",
        order_by="desc(BattingStatsSeason.season_year)",
    )
    pitching_stats = relationship(
        "PitchingStatsSeason", back_populates="player",
        order_by="desc(PitchingStatsSeason.season_year)",
    )
    projections = relationship(
        "PlayerProjection", back_populates="player",
        order_by="desc(PlayerProjection.projection_date)",
    )
