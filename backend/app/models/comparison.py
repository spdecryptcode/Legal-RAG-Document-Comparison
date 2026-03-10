"""Comparison, risk assessment, and redline models."""

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin


class Comparison(UUIDMixin, TimestampMixin, Base):
    """A comparison between two contracts."""

    __tablename__ = "comparisons"

    contract_a_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("contracts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    contract_b_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("contracts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False
    )
    overall_risk_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    overall_risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_clauses_compared: Mapped[int | None] = mapped_column(Integer, nullable=True)
    significant_changes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    results_json: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, comment="Full comparison results cache"
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by: Mapped[str | None] = mapped_column(String(36), nullable=True)

    # Relationships
    contract_a: Mapped["Contract"] = relationship(
        "Contract", foreign_keys=[contract_a_id]
    )
    contract_b: Mapped["Contract"] = relationship(
        "Contract", foreign_keys=[contract_b_id]
    )
    redlines: Mapped[list["Redline"]] = relationship(
        "Redline", back_populates="comparison", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Comparison(id={self.id}, a={self.contract_a_id}, b={self.contract_b_id})>"


class RiskAssessment(UUIDMixin, TimestampMixin, Base):
    """Risk assessment for an individual clause."""

    __tablename__ = "risk_assessments"

    clause_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("clauses.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    comparison_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("comparisons.id", ondelete="CASCADE"),
        nullable=True,
    )
    clause_type: Mapped[str] = mapped_column(String(50), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    risk_factors: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
    keywords_found: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True
    )
    recommendation: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<RiskAssessment(id={self.id}, level={self.risk_level})>"


class Redline(UUIDMixin, TimestampMixin, Base):
    """Redline result for a comparison."""

    __tablename__ = "redlines"

    comparison_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("comparisons.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    contract_a_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, comment="Source contract A ID"
    )
    contract_b_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, comment="Source contract B ID"
    )
    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False
    )
    changes_json: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, comment="Full redline changes"
    )
    total_changes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    additions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deletions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    modifications: Mapped[int | None] = mapped_column(Integer, nullable=True)
    overall_risk_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    comparison: Mapped["Comparison"] = relationship(
        "Comparison", back_populates="redlines"
    )

    def __repr__(self) -> str:
        return f"<Redline(id={self.id}, comparison={self.comparison_id})>"
