"""Semantic search endpoints."""

import time

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_required_user, rate_limit
from app.models.user import User
from app.schemas.retrieval import (
    SearchRequest,
    SearchResponse,
    SearchResult,
    SimilarClauseRequest,
    SimilarClauseResponse,
)
from app.services.retrieval import retrieval_service

router = APIRouter()


@router.post(
    "",
    response_model=SearchResponse,
    dependencies=[Depends(rate_limit)],
)
async def semantic_search(
    request: SearchRequest,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Search for clauses using semantic similarity."""
    start = time.monotonic()
    results = await retrieval_service.search(
        query=request.query,
        top_k=request.top_k,
        clause_type=request.clause_type.value if request.clause_type else None,
        contract_ids=request.contract_ids,
        score_threshold=request.score_threshold,
        use_hybrid=request.use_hybrid,
        session=session,
    )
    duration_ms = (time.monotonic() - start) * 1000

    return SearchResponse(
        query=request.query,
        results=results,
        total_results=len(results),
        retrieval_time_ms=round(duration_ms, 1),
        reranked=request.use_reranking,
    )


@router.post("/similar", response_model=SimilarClauseResponse)
async def find_similar(
    request: SimilarClauseRequest,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Find clauses similar to a specific clause."""
    results = await retrieval_service.find_similar(
        clause_id=request.clause_id,
        top_k=request.top_k,
        score_threshold=request.score_threshold,
        exclude_same_contract=request.exclude_same_contract,
        session=session,
    )

    return SimilarClauseResponse(
        source_clause_id=request.clause_id,
        similar_clauses=results,
    )
