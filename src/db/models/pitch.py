from datetime import date

from sqlalchemy import BigInteger, Boolean, Date, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class Pitch(Base):
    __tablename__ = "pitches"
    __table_args__ = (
        Index("ix_pitches_pitcher_season", "pitcher_id", "season_year"),
        Index("ix_pitches_batter_season", "batter_id", "season_year"),
        Index("ix_pitches_game_id", "game_id"),
        Index("ix_pitches_season_pitch_type", "season_year", "pitch_type"),
        UniqueConstraint(
            "game_id", "pitcher_id", "batter_id", "at_bat_number", "pitch_number",
            name="uq_pitch_identity",
        ),
    )

    game_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("games.id"), nullable=False)
    pitcher_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("players.id"), nullable=False)
    batter_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("players.id"), nullable=False)

    inning: Mapped[int] = mapped_column(Integer, nullable=False)
    top_bottom: Mapped[str] = mapped_column(String(3), nullable=False)  # Top, Bot
    at_bat_number: Mapped[int] = mapped_column(Integer, nullable=False)
    pitch_number: Mapped[int] = mapped_column(Integer, nullable=False)

    # Pitch characteristics
    pitch_type: Mapped[str | None] = mapped_column(String(5), nullable=True)
    release_speed: Mapped[float | None] = mapped_column(Float, nullable=True)
    release_spin_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    pfx_x: Mapped[float | None] = mapped_column(Float, nullable=True)
    pfx_z: Mapped[float | None] = mapped_column(Float, nullable=True)
    plate_x: Mapped[float | None] = mapped_column(Float, nullable=True)
    plate_z: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Batted ball data
    launch_speed: Mapped[float | None] = mapped_column(Float, nullable=True)
    launch_angle: Mapped[float | None] = mapped_column(Float, nullable=True)
    hit_distance: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Outcome
    events: Mapped[str | None] = mapped_column(String(50), nullable=True)
    description: Mapped[str | None] = mapped_column(String(100), nullable=True)
    zone: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stand: Mapped[str | None] = mapped_column(String(1), nullable=True)  # L, R
    p_throws: Mapped[str | None] = mapped_column(String(1), nullable=True)

    # Expected stats (from Statcast)
    estimated_ba: Mapped[float | None] = mapped_column(Float, nullable=True)  # xBA
    estimated_woba: Mapped[float | None] = mapped_column(Float, nullable=True)  # xwOBA
    woba_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    woba_denom: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Partitioning key
    game_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    season_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    is_barrel: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
