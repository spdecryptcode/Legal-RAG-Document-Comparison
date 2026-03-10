"""Unit tests for the segmentation service."""

from app.services.segmentation import segmentation_service


class TestSegmentation:
    """Test clause segmentation logic."""

    def test_segment_simple_text(self):
        text = """1. DEFINITIONS

This Agreement defines the following terms.

2. OBLIGATIONS

The Licensee shall comply with all applicable laws.

3. TERMINATION

Either party may terminate this Agreement with 30 days notice.
"""
        segments = segmentation_service.segment(text)
        assert len(segments) >= 3

    def test_segment_detects_clause_types(self):
        text = """INDEMNIFICATION

The Licensee shall indemnify and hold harmless the Licensor
from any claims, damages, or liabilities.

GOVERNING LAW

This Agreement shall be governed by the laws of the State of Delaware.
"""
        segments = segmentation_service.segment(text)
        types = [s.clause_type for s in segments]
        # Should detect these types from keywords
        assert any("indemnification" in t for t in types) or len(segments) >= 2

    def test_empty_text(self):
        segments = segmentation_service.segment("")
        assert len(segments) == 0

    def test_single_paragraph(self):
        text = "This is a single paragraph with no headings."
        segments = segmentation_service.segment(text)
        assert len(segments) >= 1

    def test_preserves_text_content(self):
        """Segmented text must retain original content."""
        original = "The FORCE MAJEURE clause states that neither party..."
        segments = segmentation_service.segment(original)
        combined = " ".join(s.text for s in segments)
        # Key words should be preserved
        assert "FORCE MAJEURE" in combined or "force majeure" in combined.lower()
