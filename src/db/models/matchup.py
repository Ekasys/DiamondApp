from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class PitcherBatterMatchup(Base):
    __tablename__ = "pitcher_batter_matchups"

    pitcher_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("players.id"), nullable=False, index=True
    )
    batter_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("players.id"), nullable=False, index=True
    )
    season_year: Mapped[int] = mapped_column(Integer, nullable=False)

    pa: Mapped[int] = mapped_column(Integer, default=0)
    ab: Mapped[int] = mapped_column(Integer, default=0)
    hits: Mapped[int] = mapped_column(Integer, default=0)
    doubles: Mapped[int] = mapped_column(Integer, default=0)
    triples: Mapped[int] = mapped_column(Integer, default=0)
    hr: Mapped[int] = mapped_column(Integer, default=0)
    bb: Mapped[int] = mapped_column(Integer, default=0)
    so: Mapped[int] = mapped_column(Integer, default=0)

    avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    obp: Mapped[float | None] = mapped_column(Float, nullable=True)
    slg: Mapped[float | None] = mapped_column(Float, nullable=True)
    woba: Mapped[float | None] = mapped_column(Float, nullable=True)
    xwoba: Mapped[float | None] = mapped_column(Float, nullable=True)

    computed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
