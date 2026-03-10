"""Clause model — a segmented section of a contract."""

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin


class Clause(UUIDMixin, TimestampMixin, Base):
    """An individual clause extracted from a contract."""

    __tablename__ = "clauses"

    contract_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("contracts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    clause_type: Mapped[str] = mapped_column(
        String(50), index=True, nullable=False, default="unknown"
    )
    clause_label: Mapped[str] = mapped_column(
        String(2000), nullable=False, comment="Heading or label text"
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    section_number: Mapped[str | None] = mapped_column(
        String(50), nullable=True, comment="e.g., '3.2.1'"
    )
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_char: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="Start offset in full text"
    )
    end_char: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="End offset in full text"
    )
    heading_confidence: Mapped[float | None] = mapped_column(
        Float, nullable=True, comment="Confidence that detected heading is correct"
    )
    classification_confidence: Mapped[float | None] = mapped_column(
        Float, nullable=True, comment="Clause type classification confidence"
    )
    risk_level: Mapped[str | None] = mapped_column(
        String(20), nullable=True, comment="critical|high|medium|low|info"
    )
    risk_keywords_found: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True
    )
    embedding_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, comment="Qdrant point ID"
    )

    # Relationships
    contract: Mapped["Contract"] = relationship("Contract", back_populates="clauses")

    def __repr__(self) -> str:
        return f"<Clause(id={self.id}, type={self.clause_type}, label={self.clause_label[:50]})>"
