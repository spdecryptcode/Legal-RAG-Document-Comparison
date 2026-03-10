"""Contract model — represents an uploaded legal document."""

from sqlalchemy import BigInteger, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin


class Contract(UUIDMixin, TimestampMixin, Base):
    """A legal contract document that has been uploaded and processed."""

    __tablename__ = "contracts"

    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str] = mapped_column(String(10), nullable=False)  # pdf, docx
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_hash: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    storage_path: Mapped[str] = mapped_column(
        String(1000), nullable=False, comment="MinIO object key"
    )
    status: Mapped[str] = mapped_column(
        String(20),
        default="uploaded",
        index=True,
        nullable=False,
        comment="uploaded|extracting|segmenting|embedding|ready|failed",
    )
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True, comment="Arbitrary doc metadata"
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_by: Mapped[str | None] = mapped_column(
        String(36), nullable=True, comment="User ID who uploaded"
    )

    # Relationships
    clauses: Mapped[list["Clause"]] = relationship(
        "Clause", back_populates="contract", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Contract(id={self.id}, filename={self.filename}, status={self.status})>"
