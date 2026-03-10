"""Unit tests for hashing utilities."""

from app.utils.hashing import content_hash, embedding_cache_key


class TestContentHash:
    def test_deterministic(self):
        data = "hello world"
        assert content_hash(data) == content_hash(data)

    def test_different_inputs_different_hashes(self):
        assert content_hash("a") != content_hash("b")

    def test_returns_hex_string(self):
        h = content_hash("test")
        assert isinstance(h, str)
        assert len(h) == 64  # SHA-256 hex length

    def test_empty_string(self):
        h = content_hash("")
        assert isinstance(h, str)
        assert len(h) == 64


class TestEmbeddingCacheKey:
    def test_returns_string(self):
        key = embedding_cache_key("some clause text")
        assert isinstance(key, str)
        assert len(key) > 0

    def test_deterministic(self):
        text = "Indemnification clause"
        assert embedding_cache_key(text) == embedding_cache_key(text)

    def test_instruction_changes_key(self):
        key1 = embedding_cache_key("text", instruction="")
        key2 = embedding_cache_key("text", instruction="search_query:")
        assert key1 != key2
