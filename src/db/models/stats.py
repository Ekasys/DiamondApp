from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base


class BattingStatsSeason(Base):
    __tablename__ = "batting_stats_season"
    __table_args__ = (
        UniqueConstraint("player_id", "season_year", name="uq_batting_player_season"),
    )

    player_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("players.id"), nullable=False, index=True
    )
    season_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    games: Mapped[int] = mapped_column(Integer, default=0)
    pa: Mapped[int] = mapped_column(Integer, default=0)
    ab: Mapped[int] = mapped_column(Integer, default=0)
    hits: Mapped[int] = mapped_column(Integer, default=0)
    doubles: Mapped[int] = mapped_column(Integer, default=0)
    triples: Mapped[int] = mapped_column(Integer, default=0)
    hr: Mapped[int] = mapped_column(Integer, default=0)
    rbi: Mapped[int] = mapped_column(Integer, default=0)
    bb: Mapped[int] = mapped_column(Integer, default=0)
    so: Mapped[int] = mapped_column(Integer, default=0)
    sb: Mapped[int] = mapped_column(Integer, default=0)

    avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    obp: Mapped[float | None] = mapped_column(Float, nullable=True)
    slg: Mapped[float | None] = mapped_column(Float, nullable=True)
    ops: Mapped[float | None] = mapped_column(Float, nullable=True)
    woba: Mapped[float | None] = mapped_column(Float, nullable=True)
    wrc_plus: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Expected stats
    xba: Mapped[float | None] = mapped_column(Float, nullable=True)
    xslg: Mapped[float | None] = mapped_column(Float, nullable=True)
    xwoba: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Quality of contact
    barrel_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    hard_hit_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    sprint_speed: Mapped[float | None] = mapped_column(Float, nullable=True)

    war: Mapped[float | None] = mapped_column(Float, nullable=True)
    computed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    player = relationship("Player", back_populates="batting_stats")


class PitchingStatsSeason(Base):
    __tablename__ = "pitching_stats_season"
    __table_args__ = (
        UniqueConstraint("player_id", "season_year", name="uq_pitching_player_season"),
    )

    player_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("players.id"), nullable=False, index=True
    )
    season_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    games: Mapped[int] = mapped_column(Integer, default=0)
    gs: Mapped[int] = mapped_column(Integer, default=0)
    ip: Mapped[float] = mapped_column(Float, default=0.0)
    hits_allowed: Mapped[int] = mapped_column(Integer, default=0)
    er: Mapped[int] = mapped_column(Integer, default=0)
    bb: Mapped[int] = mapped_column(Integer, default=0)
    so: Mapped[int] = mapped_column(Integer, default=0)
    hr_allowed: Mapped[int] = mapped_column(Integer, default=0)
    wins: Mapped[int] = mapped_column(Integer, default=0)
    losses: Mapped[int] = mapped_column(Integer, default=0)
    saves: Mapped[int] = mapped_column(Integer, default=0)

    era: Mapped[float | None] = mapped_column(Float, nullable=True)
    fip: Mapped[float | None] = mapped_column(Float, nullable=True)
    xfip: Mapped[float | None] = mapped_column(Float, nullable=True)
    whip: Mapped[float | None] = mapped_column(Float, nullable=True)
    k_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    bb_pct: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Expected stats
    xera: Mapped[float | None] = mapped_column(Float, nullable=True)
    xwoba_allowed: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Quality of contact against
    barrel_pct_against: Mapped[float | None] = mapped_column(Float, nullable=True)
    hard_hit_pct_against: Mapped[float | None] = mapped_column(Float, nullable=True)
    groundball_pct: Mapped[float | None] = mapped_column(Float, nullable=True)

    war: Mapped[float | None] = mapped_column(Float, nullable=True)
    computed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    player = relationship("Player", back_populates="pitching_stats")
