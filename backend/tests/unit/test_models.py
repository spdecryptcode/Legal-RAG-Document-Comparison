"""Unit tests for ORM models — metadata, defaults, helper functions."""

import re
from datetime import datetime, timezone

from app.models.base import generate_uuid, utc_now, Base, TimestampMixin, UUIDMixin
from app.models.user import User
from app.models.contract import Contract
from app.models.clause import Clause
from app.models.comparison import Comparison, RiskAssessment as RiskAssessmentModel, Redline
from app.models.job import Job
from app.models.audit import AuditLog


UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$", re.I
)


class TestGenerateUUID:
    def test_format(self):
        uid = generate_uuid()
        assert UUID_RE.match(uid), f"Invalid UUID4 format: {uid}"

    def test_uniqueness(self):
        ids = {generate_uuid() for _ in range(100)}
        assert len(ids) == 100


class TestUtcNow:
    def test_returns_utc(self):
        now = utc_now()
        assert isinstance(now, datetime)
        assert now.tzinfo is not None
        assert now.tzinfo == timezone.utc


class TestBaseModel:
    def test_base_is_declarative(self):
        # All ORM models should inherit from Base
        assert hasattr(Base, "metadata")
        assert hasattr(Base, "registry")


class TestTableNames:
    """Verify all models define the expected table names."""

    def test_user_table(self):
        assert User.__tablename__ == "users"

    def test_contract_table(self):
        assert Contract.__tablename__ == "contracts"

    def test_clause_table(self):
        assert Clause.__tablename__ == "clauses"

    def test_comparison_table(self):
        assert Comparison.__tablename__ == "comparisons"

    def test_risk_assessment_table(self):
        assert RiskAssessmentModel.__tablename__ == "risk_assessments"

    def test_redline_table(self):
        assert Redline.__tablename__ == "redlines"

    def test_job_table(self):
        assert Job.__tablename__ == "jobs"

    def test_audit_log_table(self):
        assert AuditLog.__tablename__ == "audit_log"


class TestModelInheritance:
    """Every model should derive from Base."""

    def test_user_inherits_base(self):
        assert issubclass(User, Base)

    def test_contract_inherits_base(self):
        assert issubclass(Contract, Base)

    def test_clause_inherits_base(self):
        assert issubclass(Clause, Base)

    def test_job_inherits_base(self):
        assert issubclass(Job, Base)


class TestModelColumns:
    """Verify expected columns exist in table metadata."""

    def test_user_columns(self):
        cols = {c.name for c in User.__table__.columns}
        assert "id" in cols
        assert "email" in cols
        assert "hashed_password" in cols

    def test_contract_columns(self):
        cols = {c.name for c in Contract.__table__.columns}
        assert "id" in cols
        assert "filename" in cols
        assert "status" in cols
        assert "content_hash" in cols

    def test_clause_columns(self):
        cols = {c.name for c in Clause.__table__.columns}
        assert "id" in cols
        assert "contract_id" in cols
        assert "clause_type" in cols
        assert "text" in cols

    def test_job_columns(self):
        cols = {c.name for c in Job.__table__.columns}
        assert "id" in cols
        assert "task_type" in cols
        assert "status" in cols
        assert "progress" in cols
