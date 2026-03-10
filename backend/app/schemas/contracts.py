"""Contract schemas for upload, listing, and detail views."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ClauseType, ContractStatus, RiskLevel


class ContractUploadResponse(BaseModel):
    """Response after uploading a contract."""

    id: str
    filename: str
    status: ContractStatus
    job_id: str
    message: str = "Contract uploaded successfully. Processing started."


class ContractSummary(BaseModel):
    """Contract summary for list views."""

    id: str
    filename: str
    file_type: str
    file_size_bytes: int
    status: ContractStatus
    page_count: int | None = None
    clause_count: int | None = None
    risk_summary: dict[str, int] | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ContractDetail(ContractSummary):
    """Full contract detail view."""

    content_hash: str
    storage_path: str
    extracted_text_preview: str | None = Field(
        None, description="First 500 characters of extracted text"
    )
    metadata: dict | None = None
    clauses: list["ClauseResponse"] = []


class ClauseResponse(BaseModel):
    """Individual clause extracted from a contract."""

    id: str
    contract_id: str
    clause_type: ClauseType
    clause_label: str
    text: str
    section_number: str | None = None
    page_number: int | None = None
    start_char: int | None = None
    end_char: int | None = None
    confidence: float | None = Field(
        None, ge=0.0, le=1.0, description="Classification confidence"
    )
    risk_level: RiskLevel | None = None
    risk_keywords_found: list[str] = []
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ContractListResponse(BaseModel):
    """Paginated list of contracts."""

    items: list[ContractSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class ContractDeleteResponse(BaseModel):
    """Response after deleting a contract."""

    id: str
    message: str = "Contract deleted successfully."
