"""Job model — tracks async processing tasks."""

from datetime import datetime

from sqlalchemy import DateTime, Float, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class Job(UUIDMixin, TimestampMixin, Base):
    """Async processing job tracker."""

    __tablename__ = "jobs"

    task_type: Mapped[str] = mapped_column(
        String(50), index=True, nullable=False,
        comment="ingestion|comparison|redline|export"
    )
    celery_task_id: Mapped[str | None] = mapped_column(
        String(255), unique=True, nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default="pending", index=True, nullable=False,
        comment="pending|in_progress|completed|failed|cancelled"
    )
    progress: Mapped[float] = mapped_column(
        Float, default=0.0, nullable=False
    )
    result_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Reference to the entity being processed
    entity_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, comment="Contract or Comparison ID"
    )
    requested_by: Mapped[str | None] = mapped_column(
        String(36), nullable=True
    )

    def __repr__(self) -> str:
        return f"<Job(id={self.id}, type={self.task_type}, status={self.status})>"
