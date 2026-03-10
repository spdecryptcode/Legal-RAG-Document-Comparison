"""Audit log model for tracking user actions."""

from sqlalchemy import String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDMixin


class AuditLog(UUIDMixin, TimestampMixin, Base):
    """Audit trail for user actions."""

    __tablename__ = "audit_log"

    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    action: Mapped[str] = mapped_column(
        String(100), index=True, nullable=False,
        comment="e.g., contract.upload, comparison.create, user.login"
    )
    entity_type: Mapped[str | None] = mapped_column(
        String(50), nullable=True, comment="contract|comparison|redline|user"
    )
    entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    details: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, comment="Action-specific metadata"
    )
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, action={self.action})>"
