"""Unit tests for text utility functions."""

from app.utils.text import normalize_text, remove_headers_footers, prepare_for_embedding


class TestNormalizeText:
    """Tests for normalize_text function."""

    def test_collapses_whitespace(self):
        assert normalize_text("hello   world") == "hello world"

    def test_trims_leading_trailing(self):
        assert normalize_text("  hello  ") == "hello"

    def test_preserves_case(self):
        """Case must be preserved for legal text."""
        text = "FORCE MAJEURE shall apply to the Licensee"
        assert normalize_text(text) == text

    def test_preserves_punctuation(self):
        """Punctuation must be preserved — legal semantics depend on it."""
        text = 'Clause 3.1(a): "shall not", but (b) applies.'
        result = normalize_text(text)
        assert '"shall not"' in result
        assert "(a)" in result or "3.1" in result

    def test_handles_empty_string(self):
        assert normalize_text("") == ""

    def test_handles_none_gracefully(self):
        """Function should handle or reject None cleanly."""
        try:
            result = normalize_text(None)  # type: ignore
            assert result == "" or result is None
        except (TypeError, AttributeError):
            pass  # Acceptable to raise


class TestRemoveHeadersFooters:
    """Tests for header/footer removal."""

    def test_removes_repeated_headers(self):
        """Headers repeated across pages should be removed."""
        pages = [
            "CONFIDENTIAL\nSome clause text on page 1",
            "CONFIDENTIAL\nMore clause text on page 2",
            "CONFIDENTIAL\nFinal clause text on page 3",
            "CONFIDENTIAL\nAppendix text on page 4",
        ]
        result = remove_headers_footers(pages)
        for page in result:
            assert "CONFIDENTIAL" not in page

    def test_preserves_body_text(self):
        """Body text that is not a repeating header/footer should remain."""
        pages = [
            "Acme Corp Header\nThis is important clause text that should remain.\nFirst body.\nMore content here.\nPage 1 of 5",
            "Acme Corp Header\nSecond page clause.\nAnother paragraph.\nStill more text.\nPage 2 of 5",
            "Acme Corp Header\nThird page clause.\nYet another paragraph.\nExtra text.\nPage 3 of 5",
            "Acme Corp Header\nFourth page clause.\nMore paragraphs.\nDetails here.\nPage 4 of 5",
            "Acme Corp Header\nFifth page clause.\nFinal paragraph.\nLast detail.\nPage 5 of 5",
        ]
        result = remove_headers_footers(pages)
        # Repeated header/footer should be removed
        for page in result:
            assert "Acme Corp Header" not in page
        # Unique body text should be preserved
        combined = "\n".join(result)
        assert "important clause text" in combined

    def test_returns_pages_unchanged_if_few(self):
        """With < 3 pages, no header/footer detection is possible."""
        pages = ["Page 1 content", "Page 2 content"]
        result = remove_headers_footers(pages)
        assert result == pages


class TestPrepareForEmbedding:
    """Tests for embedding preparation."""

    def test_adds_instruction_prefix_when_given(self):
        result = prepare_for_embedding("some text", instruction="search_query: ")
        assert result.startswith("search_query: ")

    def test_no_prefix_without_instruction(self):
        result = prepare_for_embedding("some text")
        assert result == "some text"

    def test_preserves_content(self):
        result = prepare_for_embedding("Force Majeure clause")
        assert "Force Majeure clause" in result

    def test_normalizes_text(self):
        result = prepare_for_embedding("  extra   spaces  ")
        assert result == "extra spaces"
