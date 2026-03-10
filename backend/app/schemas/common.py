"""Common schema types shared across modules."""

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TimestampMixin(BaseModel):
    """Mixin that adds created_at and updated_at fields."""

    created_at: datetime
    updated_at: datetime


class PaginationParams(BaseModel):
    """Query parameters for paginated endpoints."""

    page: int = Field(default=1, ge=1, description="Page number")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class PaginatedResponse(BaseModel):
    """Generic paginated response wrapper."""

    items: list[Any]
    total: int
    page: int
    page_size: int
    total_pages: int

    model_config = ConfigDict(from_attributes=True)


class JobStatus(str, Enum):
    """Status of an async processing job."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ContractStatus(str, Enum):
    """Processing status of a contract."""

    UPLOADED = "uploaded"
    EXTRACTING = "extracting"
    SEGMENTING = "segmenting"
    EMBEDDING = "embedding"
    READY = "ready"
    FAILED = "failed"


class RiskLevel(str, Enum):
    """Risk assessment levels."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class ClauseType(str, Enum):
    """Standard clause types recognized by the system."""

    INDEMNIFICATION = "indemnification"
    LIMITATION_OF_LIABILITY = "limitation_of_liability"
    TERMINATION = "termination"
    CONFIDENTIALITY = "confidentiality"
    INTELLECTUAL_PROPERTY = "intellectual_property"
    NON_COMPETE = "non_compete"
    PAYMENT_TERMS = "payment_terms"
    WARRANTY = "warranty"
    FORCE_MAJEURE = "force_majeure"
    GOVERNING_LAW = "governing_law"
    ASSIGNMENT = "assignment"
    DATA_PROTECTION = "data_protection"
    GENERAL = "general"
    UNKNOWN = "unknown"


class HealthStatus(BaseModel):
    """Service health status."""

    status: str = "healthy"
    version: str


class DependencyHealth(BaseModel):
    """Individual dependency health."""

    status: str
    latency_ms: float | None = None
    error: str | None = None


class DetailedHealthStatus(HealthStatus):
    """Detailed health with dependency statuses."""

    dependencies: dict[str, DependencyHealth]


class ErrorResponse(BaseModel):
    """Standard error response."""

    error: str
    detail: str | None = None
    request_id: str | None = None
