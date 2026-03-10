"""Pydantic schemas package."""

from app.schemas.auth import (
    PasswordChange,
    TokenPair,
    TokenRefresh,
    UserCreate,
    UserLogin,
    UserResponse,
)
from app.schemas.common import (
    ClauseType,
    ContractStatus,
    DetailedHealthStatus,
    ErrorResponse,
    HealthStatus,
    JobStatus,
    PaginatedResponse,
    PaginationParams,
    RiskLevel,
)
from app.schemas.comparison import (
    ClauseMatch,
    ComparisonRequest,
    ComparisonResponse,
    MissingClause,
    RiskAssessment,
    RiskSummary,
)
from app.schemas.contracts import (
    ClauseResponse,
    ContractDeleteResponse,
    ContractDetail,
    ContractListResponse,
    ContractSummary,
    ContractUploadResponse,
)
from app.schemas.jobs import JobListResponse, JobResponse
from app.schemas.redline import (
    ExportFormat,
    ExportRequest,
    ExportResponse,
    RedlineChange,
    RedlineChangeType,
    RedlineRequest,
    RedlineResponse,
)
from app.schemas.retrieval import (
    SearchRequest,
    SearchResponse,
    SearchResult,
    SimilarClauseRequest,
    SimilarClauseResponse,
)

__all__ = [
    # Auth
    "UserCreate",
    "UserLogin",
    "UserResponse",
    "TokenPair",
    "TokenRefresh",
    "PasswordChange",
    # Common
    "PaginationParams",
    "PaginatedResponse",
    "JobStatus",
    "ContractStatus",
    "RiskLevel",
    "ClauseType",
    "HealthStatus",
    "DetailedHealthStatus",
    "ErrorResponse",
    # Contracts
    "ContractUploadResponse",
    "ContractSummary",
    "ContractDetail",
    "ClauseResponse",
    "ContractListResponse",
    "ContractDeleteResponse",
    # Retrieval
    "SearchRequest",
    "SearchResponse",
    "SearchResult",
    "SimilarClauseRequest",
    "SimilarClauseResponse",
    # Comparison
    "ComparisonRequest",
    "ComparisonResponse",
    "ClauseMatch",
    "MissingClause",
    "RiskAssessment",
    "RiskSummary",
    # Redline
    "RedlineRequest",
    "RedlineResponse",
    "RedlineChange",
    "RedlineChangeType",
    "ExportRequest",
    "ExportResponse",
    "ExportFormat",
    # Jobs
    "JobResponse",
    "JobListResponse",
]
