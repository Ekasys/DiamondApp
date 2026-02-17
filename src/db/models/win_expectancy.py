from sqlalchemy import Boolean, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class WinExpectancyMatrix(Base):
    __tablename__ = "win_expectancy_matrix"

    inning: Mapped[int] = mapped_column(Integer, nullable=False)
    half: Mapped[str] = mapped_column(String(3), nullable=False)  # top, bot
    outs: Mapped[int] = mapped_column(Integer, nullable=False)
    runner_on_1b: Mapped[bool] = mapped_column(Boolean, nullable=False)
    runner_on_2b: Mapped[bool] = mapped_column(Boolean, nullable=False)
    runner_on_3b: Mapped[bool] = mapped_column(Boolean, nullable=False)
    run_differential: Mapped[int] = mapped_column(Integer, nullable=False)

    win_probability: Mapped[float] = mapped_column(Float, nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False)

    source_start_year: Mapped[int] = mapped_column(Integer, nullable=False)
    source_end_year: Mapped[int] = mapped_column(Integer, nullable=False)
