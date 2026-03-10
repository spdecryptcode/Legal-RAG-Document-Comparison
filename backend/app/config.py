"""
Application configuration using pydantic-settings.
All config is read from environment variables / .env file.
No hardcoded values — thresholds, model paths, DB URIs all configurable.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve .env relative to this file (backend/.env), not CWD
_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ──────────────────────────────────────────────────────────
    app_name: str = "Legal RAG"
    app_version: str = "0.1.0"
    env: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    frontend_url: str = "http://localhost:3000"

    # ── Database (PostgreSQL) ────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://legalrag:devpassword@localhost:5432/legal_rag"
    db_pool_size: int = 20
    db_max_overflow: int = 10
    db_echo: bool = False

    # ── Redis ────────────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    # ── Qdrant ───────────────────────────────────────────────────────
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_grpc_port: int = 6334
    qdrant_collection: str = "legal_clauses"
    qdrant_vector_size: int = 1024
    qdrant_hnsw_m: int = 16
    qdrant_hnsw_ef_construct: int = 200

    # ── MinIO / S3 ───────────────────────────────────────────────────
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket_uploads: str = "raw-uploads"
    minio_bucket_processed: str = "processed"
    minio_bucket_exports: str = "exports"
    minio_bucket_backups: str = "backups"
    minio_region: str = "us-east-1"
    minio_secure: bool = False

    # ── LLM ──────────────────────────────────────────────────────────
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "llama3.3"
    llm_api_key: str = "not-needed"
    llm_temperature: float = 0.1
    llm_top_p: float = 0.9
    llm_max_tokens: int = 1024
    llm_timeout: int = 120
    llm_batch_size: int = 5  # Clauses per prompt batch
    llm_keep_alive: str = "30m"  # Keep model loaded in Ollama (prompt prefix caching)

    # ── Embeddings ───────────────────────────────────────────────────
    embedding_model: str = "BAAI/bge-large-en-v1.5"
    embedding_device: str = "cpu"
    embedding_batch_size: int = 64
    embedding_instruction: str = "Represent this legal clause for retrieval: "
    onnx_threads_intra: int = 4
    onnx_threads_inter: int = 2

    # ── Ingestion ────────────────────────────────────────────────────
    max_upload_size_mb: int = 50
    allowed_extensions: str = ".pdf,.docx"
    ocr_enabled: bool = True
    ocr_dpi: int = 300
    ocr_language: str = "eng"
    ocr_workers: int = 4
    ocr_min_text_per_page: int = 100  # chars; below triggers OCR

    # ── Segmentation ────────────────────────────────────────────────
    chunk_target_tokens: int = 400
    chunk_max_tokens: int = 512
    chunk_min_tokens: int = 20
    chunk_overlap_tokens: int = 50
    heading_confidence_threshold: float = 0.7

    # ── Retrieval ────────────────────────────────────────────────────
    retrieval_top_k: int = 20
    retrieval_final_k: int = 5
    mmr_lambda: float = 0.7
    retrieval_cache_ttl: int = 3600  # seconds
    novelty_threshold: float = 0.60
    dense_weight: float = 0.7
    sparse_weight: float = 0.3

    # ── Auth / JWT ───────────────────────────────────────────────────
    secret_key: str = "dev-secret-key-change-in-prod"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # ── Rate Limiting ────────────────────────────────────────────────
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 100
    rate_limit_window_seconds: int = 60
    rate_limit_uploads: str = "100/minute"
    rate_limit_reads: str = "1000/minute"

    # ── Paths ────────────────────────────────────────────────────────
    risk_keywords_path: str = "config/risk_keywords.yaml"
    model_cache_dir: str = "data/models"

    @property
    def app_env(self) -> str:
        """Alias for env field used throughout the codebase."""
        return self.env

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
