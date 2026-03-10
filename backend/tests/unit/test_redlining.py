"""Unit tests for redlining service — pure-logic methods that don't need DB."""

from app.services.redlining import RedliningService
from app.schemas.redline import RedlineChange, RedlineChangeType
from app.schemas.common import ClauseType, RiskLevel


class TestComputeOverallRisk:
    """Tests for RedliningService._compute_overall_risk."""

    def setup_method(self):
        self.svc = RedliningService()

    def test_empty_changes_returns_low(self):
        assert self.svc._compute_overall_risk([]) == RiskLevel.LOW

    def test_single_critical(self):
        changes = [
            RedlineChange(
                clause_type=ClauseType.GENERAL,
                change_type=RedlineChangeType.MODIFICATION,
                original_text="text",
                risk_level=RiskLevel.CRITICAL,
            )
        ]
        assert self.svc._compute_overall_risk(changes) == RiskLevel.CRITICAL

    def test_mixed_returns_highest(self):
        changes = [
            RedlineChange(
                clause_type=ClauseType.GENERAL,
                change_type=RedlineChangeType.MODIFICATION,
                original_text="a",
                risk_level=RiskLevel.LOW,
            ),
            RedlineChange(
                clause_type=ClauseType.TERMINATION,
                change_type=RedlineChangeType.DELETION,
                original_text="b",
                risk_level=RiskLevel.HIGH,
            ),
            RedlineChange(
                clause_type=ClauseType.GENERAL,
                change_type=RedlineChangeType.ADDITION,
                original_text="c",
                risk_level=RiskLevel.MEDIUM,
            ),
        ]
        assert self.svc._compute_overall_risk(changes) == RiskLevel.HIGH

    def test_all_low(self):
        changes = [
            RedlineChange(
                clause_type=ClauseType.GENERAL,
                change_type=RedlineChangeType.NO_CHANGE,
                original_text="x",
                risk_level=RiskLevel.LOW,
            )
            for _ in range(5)
        ]
        assert self.svc._compute_overall_risk(changes) == RiskLevel.LOW


class TestParseRisk:
    """Tests for RedliningService._parse_risk."""

    def setup_method(self):
        self.svc = RedliningService()

    def test_critical(self):
        assert self.svc._parse_risk("critical") == RiskLevel.CRITICAL

    def test_high(self):
        assert self.svc._parse_risk("high") == RiskLevel.HIGH

    def test_medium(self):
        assert self.svc._parse_risk("medium") == RiskLevel.MEDIUM

    def test_low(self):
        assert self.svc._parse_risk("low") == RiskLevel.LOW

    def test_case_insensitive(self):
        assert self.svc._parse_risk("HIGH") == RiskLevel.HIGH
        assert self.svc._parse_risk("Critical") == RiskLevel.CRITICAL

    def test_unknown_defaults_low(self):
        assert self.svc._parse_risk("extreme") == RiskLevel.LOW
        assert self.svc._parse_risk("") == RiskLevel.LOW


class TestPairClausesByType:
    """Tests for RedliningService._pair_clauses_by_type using mock objects."""

    def setup_method(self):
        self.svc = RedliningService()

    def _make_clause(self, clause_type, text="text"):
        """Create a mock clause-like object."""
        import uuid

        class MockClause:
            pass

        c = MockClause()
        c.id = str(uuid.uuid4())
        c.clause_type = clause_type
        c.text = text
        return c

    def test_matching_types(self):
        a = [
            self._make_clause("indemnification", "The company shall indemnify all parties"),
            self._make_clause("termination", "Either party may terminate with notice"),
        ]
        b = [
            self._make_clause("indemnification", "Developer indemnifies against all losses"),
            self._make_clause("termination", "This agreement terminates upon written notice"),
        ]
        pairs = self.svc._pair_clauses_by_type(a, b)
        assert len(pairs) == 2

    def test_no_matching_types(self):
        a = [self._make_clause("indemnification")]
        b = [self._make_clause("termination")]
        pairs = self.svc._pair_clauses_by_type(a, b)
        assert len(pairs) == 0

    def test_empty_lists(self):
        pairs = self.svc._pair_clauses_by_type([], [])
        assert pairs == []

    def test_uneven_counts(self):
        a = [
            self._make_clause("indemnification", "a1"),
            self._make_clause("indemnification", "a2"),
        ]
        b = [self._make_clause("indemnification", "b1")]
        pairs = self.svc._pair_clauses_by_type(a, b)
        # Only one pair — the second clause in A has no match
        assert len(pairs) == 1
