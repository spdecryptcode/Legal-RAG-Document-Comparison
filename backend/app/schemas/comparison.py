"""Comparison and analysis schemas."""

from pydantic import BaseModel, Field

from app.schemas.common import ClauseType, RiskLevel


class ComparisonRequest(BaseModel):
    """Request to compare two contracts."""

    contract_id_a: str = Field(description="First contract ID (source)")
    contract_id_b: str = Field(description="Second contract ID (target)")
    clause_types: list[ClauseType] | None = Field(
        None, description="Filter to specific clause types. None = all."
    )


class ClauseMatch(BaseModel):
    """A matched pair of clauses between two contracts."""

    clause_a_id: str
    clause_b_id: str
    clause_type: ClauseType
    clause_a_label: str
    clause_b_label: str
    clause_a_text: str
    clause_b_text: str
    similarity_score: float = Field(ge=0.0, le=1.0)
    is_significant_change: bool
    is_novel: bool = Field(
        False,
        description="True if best match is below novelty threshold — no close precedent",
    )
    diff_summary: str | None = Field(
        None, description="Human-readable diff summary"
    )


class MissingClause(BaseModel):
    """A clause present in one contract but not the other."""

    clause_id: str
    clause_type: ClauseType
    clause_label: str
    text: str
    present_in: str = Field(description="Which contract has this clause: 'a' or 'b'")
    risk_level: RiskLevel
    requires_manual_review: bool = Field(
        True,
        description="Missing clauses have no precedent — always flag for review",
    )


class RiskAssessment(BaseModel):
    """Risk assessment for a clause or comparison."""

    clause_type: ClauseType
    risk_level: RiskLevel
    risk_score: float = Field(ge=0.0, le=1.0)
    risk_factors: list[str] = Field(description="Reasons for the risk level")
    keywords_found: list[str] = Field(description="Matched risk keywords")
    recommendation: str | None = None


class ComparisonResponse(BaseModel):
    """Full comparison result between two contracts."""

    comparison_id: str
    contract_a_id: str
    contract_b_id: str
    contract_a_filename: str
    contract_b_filename: str
    matched_clauses: list[ClauseMatch]
    missing_in_a: list[MissingClause]
    missing_in_b: list[MissingClause]
    risk_assessments: list[RiskAssessment]
    overall_risk_level: RiskLevel
    overall_risk_score: float = Field(ge=0.0, le=1.0)
    total_clauses_compared: int
    significant_changes: int
    processing_time_ms: float


class RiskSummary(BaseModel):
    """Aggregated risk summary for a contract."""

    contract_id: str
    contract_filename: str
    overall_risk_level: RiskLevel
    overall_risk_score: float
    clause_risks: list[RiskAssessment]
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
