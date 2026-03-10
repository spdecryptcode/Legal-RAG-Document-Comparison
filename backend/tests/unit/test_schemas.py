"""Unit tests for all Pydantic schemas — validation, defaults, constraints."""

import pytest
from datetime import datetime
from pydantic import ValidationError

from app.schemas.common import (
    PaginationParams,
    PaginatedResponse,
    JobStatus,
    ContractStatus,
    RiskLevel,
    ClauseType,
    HealthStatus,
    DependencyHealth,
    DetailedHealthStatus,
    ErrorResponse,
    TimestampMixin,
)
from app.schemas.auth import (
    UserCreate,
    UserLogin,
    UserResponse,
    TokenPair,
    TokenRefresh,
    PasswordChange,
)
from app.schemas.contracts import (
    ContractUploadResponse,
    ContractSummary,
    ContractDetail,
    ClauseResponse,
    ContractListResponse,
    ContractDeleteResponse,
)
from app.schemas.retrieval import (
    SearchRequest,
    SearchResult,
    SearchResponse,
    SimilarClauseRequest,
    SimilarClauseResponse,
)
from app.schemas.comparison import (
    ComparisonRequest,
    ClauseMatch,
    MissingClause,
    RiskAssessment,
    ComparisonResponse,
    RiskSummary,
)
from app.schemas.jobs import JobResponse, JobListResponse
from app.schemas.redline import (
    RedlineChangeType,
    ExportFormat,
    RedlineRequest,
    RedlineChange,
    RedlineResponse,
    ExportRequest,
    ExportResponse,
)


# ── Common Schemas ──────────────────────────────────────────────────


class TestPaginationParams:
    def test_defaults(self):
        p = PaginationParams()
        assert p.page == 1
        assert p.page_size == 20

    def test_offset_calculation(self):
        p = PaginationParams(page=3, page_size=10)
        assert p.offset == 20

    def test_page_min_constraint(self):
        with pytest.raises(ValidationError):
            PaginationParams(page=0)

    def test_page_size_max_constraint(self):
        with pytest.raises(ValidationError):
            PaginationParams(page_size=101)

    def test_page_size_min_constraint(self):
        with pytest.raises(ValidationError):
            PaginationParams(page_size=0)


class TestEnums:
    def test_job_status_values(self):
        assert JobStatus.PENDING == "pending"
        assert JobStatus.IN_PROGRESS == "in_progress"
        assert JobStatus.COMPLETED == "completed"
        assert JobStatus.FAILED == "failed"
        assert JobStatus.CANCELLED == "cancelled"

    def test_contract_status_values(self):
        assert ContractStatus.UPLOADED == "uploaded"
        assert ContractStatus.READY == "ready"
        assert ContractStatus.FAILED == "failed"

    def test_risk_level_values(self):
        assert RiskLevel.CRITICAL == "critical"
        assert RiskLevel.HIGH == "high"
        assert RiskLevel.MEDIUM == "medium"
        assert RiskLevel.LOW == "low"
        assert RiskLevel.INFO == "info"

    def test_clause_type_values(self):
        assert ClauseType.INDEMNIFICATION == "indemnification"
        assert ClauseType.TERMINATION == "termination"
        assert ClauseType.GENERAL == "general"
        assert ClauseType.UNKNOWN == "unknown"
        # ensure all 14 values exist
        assert len(ClauseType) == 14

    def test_redline_change_type(self):
        assert RedlineChangeType.ADDITION == "addition"
        assert RedlineChangeType.DELETION == "deletion"
        assert RedlineChangeType.MODIFICATION == "modification"
        assert RedlineChangeType.NO_CHANGE == "no_change"

    def test_export_format(self):
        assert ExportFormat.DOCX == "docx"
        assert ExportFormat.PDF == "pdf"
        assert ExportFormat.JSON == "json"
        assert ExportFormat.HTML == "html"


class TestPaginatedResponse:
    def test_construction(self):
        r = PaginatedResponse(
            items=["a", "b"], total=100, page=1, page_size=20, total_pages=5
        )
        assert r.items == ["a", "b"]
        assert r.total_pages == 5


class TestHealthStatus:
    def test_defaults(self):
        h = HealthStatus(version="0.1.0")
        assert h.status == "healthy"
        assert h.version == "0.1.0"


class TestDependencyHealth:
    def test_optional_fields(self):
        d = DependencyHealth(status="up")
        assert d.latency_ms is None
        assert d.error is None


class TestErrorResponse:
    def test_construction(self):
        e = ErrorResponse(error="not_found", detail="Resource missing")
        assert e.error == "not_found"
        assert e.detail == "Resource missing"


# ── Auth Schemas ────────────────────────────────────────────────────


class TestUserCreate:
    def test_valid(self):
        u = UserCreate(
            email="test@example.com", password="securepass", full_name="John"
        )
        assert u.email == "test@example.com"

    def test_invalid_email(self):
        with pytest.raises(ValidationError):
            UserCreate(email="not-an-email", password="securepass", full_name="John")

    def test_password_too_short(self):
        with pytest.raises(ValidationError):
            UserCreate(email="a@b.com", password="short", full_name="John")

    def test_password_too_long(self):
        with pytest.raises(ValidationError):
            UserCreate(email="a@b.com", password="x" * 129, full_name="John")

    def test_empty_full_name(self):
        with pytest.raises(ValidationError):
            UserCreate(email="a@b.com", password="securepass", full_name="")


class TestUserLogin:
    def test_valid(self):
        u = UserLogin(email="a@b.com", password="pass")
        assert u.email == "a@b.com"

    def test_invalid_email(self):
        with pytest.raises(ValidationError):
            UserLogin(email="nope", password="pass")


class TestTokenPair:
    def test_default_type(self):
        t = TokenPair(
            access_token="at", refresh_token="rt", expires_in=1800
        )
        assert t.token_type == "bearer"


class TestPasswordChange:
    def test_valid(self):
        p = PasswordChange(current_password="old", new_password="newpass12")
        assert p.new_password == "newpass12"

    def test_new_password_too_short(self):
        with pytest.raises(ValidationError):
            PasswordChange(current_password="old", new_password="short")


# ── Contract Schemas ────────────────────────────────────────────────


class TestContractUploadResponse:
    def test_default_message(self):
        r = ContractUploadResponse(
            id="1", filename="test.pdf", status=ContractStatus.UPLOADED, job_id="j1"
        )
        assert "uploaded successfully" in r.message.lower()


class TestClauseResponse:
    def test_confidence_bounds(self):
        with pytest.raises(ValidationError):
            ClauseResponse(
                id="1",
                contract_id="c1",
                clause_type=ClauseType.GENERAL,
                clause_label="Clause 1",
                text="text",
                confidence=1.5,
                created_at=datetime.now(),
            )

    def test_valid_confidence(self):
        c = ClauseResponse(
            id="1",
            contract_id="c1",
            clause_type=ClauseType.GENERAL,
            clause_label="Clause 1",
            text="text",
            confidence=0.8,
            created_at=datetime.now(),
        )
        assert c.confidence == 0.8

    def test_default_risk_keywords(self):
        c = ClauseResponse(
            id="1",
            contract_id="c1",
            clause_type=ClauseType.GENERAL,
            clause_label="Clause 1",
            text="text",
            created_at=datetime.now(),
        )
        assert c.risk_keywords_found == []


class TestContractDeleteResponse:
    def test_default_message(self):
        r = ContractDeleteResponse(id="1")
        assert "deleted" in r.message.lower()


# ── Retrieval Schemas ───────────────────────────────────────────────


class TestSearchRequest:
    def test_defaults(self):
        s = SearchRequest(query="indemnification clause")
        assert s.top_k == 10
        assert s.score_threshold == 0.5
        assert s.use_reranking is True
        assert s.use_hybrid is True

    def test_query_too_short(self):
        with pytest.raises(ValidationError):
            SearchRequest(query="ab")

    def test_query_too_long(self):
        with pytest.raises(ValidationError):
            SearchRequest(query="x" * 2001)

    def test_top_k_bounds(self):
        with pytest.raises(ValidationError):
            SearchRequest(query="test query", top_k=0)
        with pytest.raises(ValidationError):
            SearchRequest(query="test query", top_k=51)

    def test_score_threshold_bounds(self):
        with pytest.raises(ValidationError):
            SearchRequest(query="test query", score_threshold=-0.1)
        with pytest.raises(ValidationError):
            SearchRequest(query="test query", score_threshold=1.1)


class TestSimilarClauseRequest:
    def test_top_k_bounds(self):
        with pytest.raises(ValidationError):
            SimilarClauseRequest(clause_id="c1", top_k=0)
        with pytest.raises(ValidationError):
            SimilarClauseRequest(clause_id="c1", top_k=21)


# ── Comparison Schemas ──────────────────────────────────────────────


class TestClauseMatch:
    def test_similarity_score_bounds(self):
        with pytest.raises(ValidationError):
            ClauseMatch(
                clause_a_id="1",
                clause_b_id="2",
                clause_type=ClauseType.GENERAL,
                clause_a_label="A",
                clause_b_label="B",
                clause_a_text="text a",
                clause_b_text="text b",
                similarity_score=1.5,
                is_significant_change=False,
            )


class TestComparisonRequest:
    def test_construction(self):
        r = ComparisonRequest(contract_id_a="a", contract_id_b="b")
        assert r.clause_types is None


# ── Redline Schemas ─────────────────────────────────────────────────


class TestRedlineChange:
    def test_confidence_bounds(self):
        with pytest.raises(ValidationError):
            RedlineChange(
                clause_type=ClauseType.GENERAL,
                change_type=RedlineChangeType.MODIFICATION,
                original_text="orig",
                confidence=1.5,
            )

    def test_defaults(self):
        r = RedlineChange(
            clause_type=ClauseType.GENERAL,
            change_type=RedlineChangeType.MODIFICATION,
            original_text="orig",
        )
        assert r.risk_level == RiskLevel.LOW
        assert r.confidence == 0.5
        assert r.risk_factors == []


class TestExportRequest:
    def test_default_format(self):
        r = ExportRequest(redline_id="r1")
        assert r.format == ExportFormat.DOCX
        assert r.include_comments is True
        assert r.include_summary is True


# ── Job Schemas ─────────────────────────────────────────────────────


class TestJobResponse:
    def test_progress_bounds(self):
        with pytest.raises(ValidationError):
            JobResponse(
                id="j1",
                task_type="ingestion",
                status=JobStatus.IN_PROGRESS,
                progress=101.0,
                created_at=datetime.now(),
            )

    def test_defaults(self):
        j = JobResponse(
            id="j1",
            task_type="ingestion",
            status=JobStatus.PENDING,
            created_at=datetime.now(),
        )
        assert j.progress == 0.0
        assert j.result is None
        assert j.error is None
