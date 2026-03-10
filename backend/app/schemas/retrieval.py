"""Retrieval and search schemas."""

from pydantic import BaseModel, Field

from app.schemas.common import ClauseType


class SearchRequest(BaseModel):
    """Semantic search request."""

    query: str = Field(min_length=3, max_length=2000, description="Search query text")
    top_k: int = Field(default=10, ge=1, le=50, description="Number of results")
    clause_type: ClauseType | None = Field(
        None, description="Filter by clause type"
    )
    contract_ids: list[str] | None = Field(
        None, description="Filter to specific contracts"
    )
    score_threshold: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Minimum relevance score"
    )
    use_reranking: bool = Field(
        default=True, description="Apply cross-encoder reranking"
    )
    use_hybrid: bool = Field(
        default=True, description="Use hybrid dense + sparse retrieval"
    )


class SearchResult(BaseModel):
    """Single search result."""

    clause_id: str
    contract_id: str
    contract_filename: str
    clause_type: ClauseType
    clause_label: str
    text: str
    score: float = Field(ge=0.0, le=1.0, description="Relevance score")
    section_number: str | None = None
    page_number: int | None = None
    highlights: list[str] = Field(
        default_factory=list, description="Highlighted text snippets"
    )


class SearchResponse(BaseModel):
    """Search results response."""

    query: str
    results: list[SearchResult]
    total_results: int
    retrieval_time_ms: float
    reranked: bool


class SimilarClauseRequest(BaseModel):
    """Find clauses similar to a given clause."""

    clause_id: str = Field(description="Source clause ID")
    top_k: int = Field(default=5, ge=1, le=20)
    score_threshold: float = Field(default=0.6, ge=0.0, le=1.0)
    exclude_same_contract: bool = Field(
        default=True, description="Exclude clauses from the same contract"
    )


class SimilarClauseResponse(BaseModel):
    """Similar clauses result."""

    source_clause_id: str
    similar_clauses: list[SearchResult]
