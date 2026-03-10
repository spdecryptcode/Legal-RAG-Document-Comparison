"""Unit tests for the comparison service."""

import pytest

from app.services.comparison import ComparisonService


class TestComparisonService:
    """Test comparison logic (no DB needed)."""

    def setup_method(self):
        self.service = ComparisonService()

    def test_get_threshold_default(self):
        """Unknown clause type gets default threshold."""
        threshold = self.service._get_threshold("unknown_type")
        assert 0.0 < threshold <= 1.0

    def test_get_threshold_known_type(self):
        """Known clause types should have configured thresholds."""
        # indemnification is in risk_keywords.yaml
        threshold = self.service._get_threshold("indemnification")
        assert isinstance(threshold, float)

    def test_missing_clause_risk(self):
        """Missing clause should return a valid risk level."""
        risk = self.service._missing_clause_risk("indemnification")
        assert risk.value in ("critical", "high", "medium", "low", "info")

    def test_generate_recommendation_high_risk(self):
        from app.schemas.common import RiskLevel
        rec = self.service._generate_recommendation(
            "indemnification", RiskLevel.HIGH, ["unlimited liability"]
        )
        assert "review" in rec.lower() or "indemnification" in rec.lower()

    def test_generate_recommendation_low_risk(self):
        from app.schemas.common import RiskLevel
        rec = self.service._generate_recommendation(
            "definitions", RiskLevel.LOW, []
        )
        assert "no significant" in rec.lower()
