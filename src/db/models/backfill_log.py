"""Backfill progress tracking model."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import Base


class BackfillLog(Base):
    """Tracks backfill step completion for resumable ingestion.

    Each step_name uniquely identifies a unit of work (e.g. "teams",
    "statcast:2024:03-20_03-26"). On re-run, completed steps are
    skipped and failed steps are retried.
    """

    __tablename__ = "backfill_log"
    __table_args__ = (
        UniqueConstraint("step_name", name="uq_backfill_log_step_name"),
    )

    step_name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="started"
    )  # started, completed, failed
    rows_affected: Mapped[int] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
