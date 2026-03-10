"""
Custom exception hierarchy for the Legal RAG system.
All exceptions produce structured error responses via FastAPI exception handlers.
"""

from __future__ import annotations


class LegalRAGError(Exception):
    """Base exception for all Legal RAG errors."""

    def __init__(self, message: str, detail: str | None = None) -> None:
        self.message = message
        self.detail = detail
        super().__init__(message)


# ── Ingestion Errors ──────────────────────────────────────────────────


class FileValidationError(LegalRAGError):
    """Raised when an uploaded file fails validation."""
    pass


class UnsupportedFileTypeError(FileValidationError):
    """Raised when the file type is not .docx or .pdf."""
    pass


class FileTooLargeError(FileValidationError):
    """Raised when the file exceeds the max upload size."""
    pass


class CorruptedFileError(FileValidationError):
    """Raised when the file is corrupted or encrypted."""
    pass


class DuplicateContractError(LegalRAGError):
    """Raised when a contract with the same content hash already exists."""

    def __init__(self, message: str = "Duplicate contract detected") -> None:
        super().__init__(message=message)


class ExtractionError(LegalRAGError):
    """Raised when text extraction from a document fails."""
    pass


# ── Retrieval Errors ──────────────────────────────────────────────────


class RetrievalError(LegalRAGError):
    """Raised when vector retrieval fails."""
    pass


class RetrievalUnavailableError(RetrievalError):
    """Raised when Qdrant is unreachable — triggers graceful degradation."""
    pass


# ── LLM Errors ────────────────────────────────────────────────────────


class LLMError(LegalRAGError):
    """Raised when LLM inference fails."""
    pass


class LLMValidationError(LLMError):
    """Raised when LLM output fails post-validation."""
    pass


class LLMTimeoutError(LLMError):
    """Raised when LLM inference times out."""
    pass


# ── Auth Errors ───────────────────────────────────────────────────────


class AuthenticationError(LegalRAGError):
    """Raised on invalid credentials."""
    pass


class TokenExpiredError(AuthenticationError):
    """Raised when a JWT token has expired."""
    pass


# ── Not Found ─────────────────────────────────────────────────────────


class ContractNotFoundError(LegalRAGError):
    """Raised when a contract or related entity is not found."""

    def __init__(self, message: str = "Contract not found") -> None:
        super().__init__(message=message)


class ClauseNotFoundError(LegalRAGError):
    """Raised when a clause is not found."""

    def __init__(self, message: str = "Clause not found") -> None:
        super().__init__(message=message)


class JobNotFoundError(LegalRAGError):
    """Raised when a job is not found."""

    def __init__(self, message: str = "Job not found") -> None:
        super().__init__(message=message)


# ── Processing Errors ─────────────────────────────────────────────────


class SegmentationError(LegalRAGError):
    """Raised when clause segmentation fails."""
    pass


class EmbeddingError(LegalRAGError):
    """Raised when embedding generation fails."""
    pass


class ComparisonError(LegalRAGError):
    """Raised when clause comparison fails."""
    pass


class ExportError(LegalRAGError):
    """Raised when report export fails."""
    pass
