"""Unit tests for application configuration."""

import os

from app.config import Settings, get_settings


class TestSettingsDefaults:
    """Verify key default values for Settings."""

    def test_app_name(self):
        s = Settings()
        assert s.app_name == "Legal RAG"

    def test_app_version(self):
        s = Settings()
        assert s.app_version == "0.1.0"

    def test_env_default(self):
        s = Settings()
        assert s.env == "development"

    def test_debug_default_false(self):
        s = Settings()
        assert s.debug is False

    def test_log_level(self):
        s = Settings()
        assert s.log_level == "INFO"

    def test_api_prefix(self):
        s = Settings()
        assert s.api_v1_prefix == "/api/v1"

    def test_jwt_defaults(self):
        s = Settings()
        assert s.jwt_algorithm == "HS256"
        assert s.access_token_expire_minutes == 30
        assert s.refresh_token_expire_days == 7

    def test_embedding_defaults(self):
        s = Settings()
        assert s.embedding_model == "BAAI/bge-large-en-v1.5"
        assert s.embedding_batch_size == 64

    def test_retrieval_defaults(self):
        s = Settings()
        assert s.retrieval_top_k == 20
        assert s.retrieval_final_k == 5
        assert 0.0 <= s.mmr_lambda <= 1.0

    def test_qdrant_defaults(self):
        s = Settings()
        assert s.qdrant_host == "localhost"
        assert s.qdrant_port == 6333
        assert s.qdrant_collection == "legal_clauses"
        assert s.qdrant_vector_size == 1024


class TestComputedProperties:
    def test_app_env_alias(self):
        s = Settings()
        assert s.app_env == s.env

    def test_max_upload_size_bytes(self):
        s = Settings()
        assert s.max_upload_size_bytes == s.max_upload_size_mb * 1024 * 1024

    def test_max_upload_size_bytes_value(self):
        s = Settings()
        # 50 MB default
        assert s.max_upload_size_bytes == 50 * 1024 * 1024


class TestGetSettings:
    def test_returns_settings_instance(self):
        s = get_settings()
        assert isinstance(s, Settings)

    def test_cached(self):
        """get_settings is lru_cached so should return same object."""
        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2


class TestAllowedExtensions:
    def test_default_extensions(self):
        s = Settings()
        assert ".pdf" in s.allowed_extensions
        assert ".docx" in s.allowed_extensions
