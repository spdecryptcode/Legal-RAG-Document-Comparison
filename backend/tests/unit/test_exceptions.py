"""Unit tests for custom exception hierarchy."""

import pytest

from app.utils.exceptions import (
    LegalRAGError,
    FileValidationError,
    UnsupportedFileTypeError,
    FileTooLargeError,
    CorruptedFileError,
    DuplicateContractError,
    ExtractionError,
    RetrievalError,
    RetrievalUnavailableError,
    LLMError,
    LLMValidationError,
    LLMTimeoutError,
    AuthenticationError,
    TokenExpiredError,
    ContractNotFoundError,
    ClauseNotFoundError,
    JobNotFoundError,
    SegmentationError,
    EmbeddingError,
    ComparisonError,
    ExportError,
)


class TestLegalRAGError:
    def test_message_and_detail(self):
        e = LegalRAGError("Something broke", detail="More info")
        assert e.message == "Something broke"
        assert e.detail == "More info"
        assert str(e) == "Something broke"

    def test_detail_defaults_none(self):
        e = LegalRAGError("oops")
        assert e.detail is None


class TestExceptionHierarchy:
    """All custom exceptions must inherit from LegalRAGError."""

    @pytest.mark.parametrize(
        "exc_class",
        [
            FileValidationError,
            UnsupportedFileTypeError,
            FileTooLargeError,
            CorruptedFileError,
            DuplicateContractError,
            ExtractionError,
            RetrievalError,
            RetrievalUnavailableError,
            LLMError,
            LLMValidationError,
            LLMTimeoutError,
            AuthenticationError,
            TokenExpiredError,
            ContractNotFoundError,
            ClauseNotFoundError,
            JobNotFoundError,
            SegmentationError,
            EmbeddingError,
            ComparisonError,
            ExportError,
        ],
    )
    def test_inherits_from_base(self, exc_class):
        assert issubclass(exc_class, LegalRAGError)

    def test_file_validation_subtypes(self):
        assert issubclass(UnsupportedFileTypeError, FileValidationError)
        assert issubclass(FileTooLargeError, FileValidationError)
        assert issubclass(CorruptedFileError, FileValidationError)

    def test_retrieval_subtypes(self):
        assert issubclass(RetrievalUnavailableError, RetrievalError)

    def test_llm_subtypes(self):
        assert issubclass(LLMValidationError, LLMError)
        assert issubclass(LLMTimeoutError, LLMError)

    def test_auth_subtypes(self):
        assert issubclass(TokenExpiredError, AuthenticationError)


class TestDefaultMessages:
    """Exceptions with custom __init__ should use default messages."""

    def test_duplicate_contract_default(self):
        e = DuplicateContractError()
        assert e.message == "Duplicate contract detected"

    def test_contract_not_found_default(self):
        e = ContractNotFoundError()
        assert e.message == "Contract not found"

    def test_clause_not_found_default(self):
        e = ClauseNotFoundError()
        assert e.message == "Clause not found"

    def test_job_not_found_default(self):
        e = JobNotFoundError()
        assert e.message == "Job not found"

    def test_custom_message_overrides(self):
        e = ContractNotFoundError("Custom: ID=abc")
        assert e.message == "Custom: ID=abc"


class TestExceptionsCatchable:
    """Exceptions should be catchable by their parent types."""

    def test_catch_as_legal_rag_error(self):
        with pytest.raises(LegalRAGError):
            raise TokenExpiredError("expired")

    def test_catch_as_file_validation(self):
        with pytest.raises(FileValidationError):
            raise FileTooLargeError("too big")

    def test_catch_as_retrieval(self):
        with pytest.raises(RetrievalError):
            raise RetrievalUnavailableError("down")

    def test_catch_as_llm(self):
        with pytest.raises(LLMError):
            raise LLMTimeoutError("timeout")

    def test_catch_as_auth(self):
        with pytest.raises(AuthenticationError):
            raise TokenExpiredError("expired")
