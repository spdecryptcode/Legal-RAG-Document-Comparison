"""Redlining and export schemas."""

from enum import Enum

from pydantic import BaseModel, Field

from app.schemas.common import ClauseType, RiskLevel


class RedlineChangeType(str, Enum):
    """Type of change in a redline."""

    ADDITION = "addition"
    DELETION = "deletion"
    MODIFICATION = "modification"
    NO_CHANGE = "no_change"


class RedlineRequest(BaseModel):
    """Request to generate redline suggestions."""

    comparison_id: str = Field(description="Comparison ID to generate redlines for")
    clause_types: list[ClauseType] | None = Field(
        None, description="Filter to specific clause types"
    )
    include_suggestions: bool = Field(
        default=True, description="Include AI-generated language suggestions"
    )


class RedlineChange(BaseModel):
    """A single redline change."""

    clause_type: ClauseType
    change_type: RedlineChangeType
    original_text: str
    suggested_text: str | None = None
    clause_label: str | None = None
    diff_html: str | None = Field(None, description="HTML-formatted diff")
    justification: str | None = Field(
        None, description="AI explanation for the suggested change"
    )
    risk_level: RiskLevel = RiskLevel.LOW
    risk_factors: list[str] = Field(default_factory=list)
    confidence: float = Field(
        default=0.5, ge=0.0, le=1.0, description="AI confidence in the suggestion"
    )
    source_clause_id: str | None = None
    target_clause_id: str | None = None


class RedlineResponse(BaseModel):
    """Full redline result."""

    redline_id: str
    comparison_id: str
    contract_a_id: str | None = None
    contract_b_id: str | None = None
    contract_a_filename: str | None = None
    contract_b_filename: str | None = None
    changes: list[RedlineChange]
    total_changes: int
    additions: int = 0
    deletions: int = 0
    modifications: int = 0
    overall_risk_level: RiskLevel = RiskLevel.LOW
    overall_assessment: str | None = None
    processing_time_ms: float = 0.0


class ExportFormat(str, Enum):
    """Supported export formats."""

    DOCX = "docx"
    PDF = "pdf"
    JSON = "json"
    HTML = "html"


class ExportRequest(BaseModel):
    """Request to export a redline document."""

    redline_id: str
    format: ExportFormat = ExportFormat.DOCX
    include_comments: bool = Field(
        default=True, description="Include risk comments in the document"
    )
    include_summary: bool = Field(
        default=True, description="Include executive summary page"
    )


class ExportResponse(BaseModel):
    """Export result with download link."""

    export_id: str
    redline_id: str
    format: ExportFormat
    filename: str
    download_url: str
    file_size_bytes: int | None = None
    expires_at: str | None = Field(None, description="Pre-signed URL expiration time")
