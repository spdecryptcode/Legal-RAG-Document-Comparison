"""Contract comparison and risk analysis endpoints."""

import time

import structlog
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_required_user
from app.models.user import User
from app.schemas.comparison import ComparisonRequest, ComparisonResponse, RiskSummary
from app.utils.exceptions import ContractNotFoundError

logger = structlog.get_logger(__name__)

router = APIRouter()


@router.post("/compare", status_code=201)
async def compare_contracts(
    request: ComparisonRequest,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Compare two contracts inline (no Celery required).

    Runs clause matching, diff analysis, and risk assessment synchronously
    and returns the full comparison result.
    """
    from sqlalchemy import select

    from app.models.contract import Contract
    from app.models.comparison import Comparison
    from app.models.job import Job

    # Verify both contracts exist and are ready
    for cid, label in [
        (request.contract_id_a, "A"),
        (request.contract_id_b, "B"),
    ]:
        result = await session.execute(
            select(Contract).where(Contract.id == cid)
        )
        contract = result.scalar_one_or_none()
        if not contract:
            raise ContractNotFoundError(f"Contract {label} ({cid}) not found")
        if contract.status != "ready":
            raise ContractNotFoundError(
                f"Contract {label} is not ready (status: {contract.status})"
            )

    # Create comparison record
    comparison = Comparison(
        contract_a_id=request.contract_id_a,
        contract_b_id=request.contract_id_b,
        status="in_progress",
        requested_by=user.id,
    )
    session.add(comparison)
    await session.flush()

    # Create job record
    job = Job(
        task_type="comparison",
        status="in_progress",
        entity_id=comparison.id,
        requested_by=user.id,
    )
    session.add(job)
    await session.flush()

    # Run comparison inline
    try:
        from app.services.comparison import comparison_service

        clause_types_filter = (
            [ct.value for ct in request.clause_types]
            if request.clause_types
            else None
        )

        comp_result = await comparison_service.compare_contracts(
            contract_a_id=request.contract_id_a,
            contract_b_id=request.contract_id_b,
            clause_types_filter=clause_types_filter,
            session=session,
        )

        # Store results in comparison record
        comparison.status = "completed"
        comparison.overall_risk_level = comp_result.overall_risk_level.value if hasattr(comp_result.overall_risk_level, 'value') else comp_result.overall_risk_level
        comparison.overall_risk_score = comp_result.overall_risk_score
        comparison.total_clauses_compared = comp_result.total_clauses_compared
        comparison.significant_changes = comp_result.significant_changes
        comparison.results_json = comp_result.model_dump(mode="json")

        job.status = "completed"
        logger.info(
            "comparison_completed",
            comparison_id=comparison.id,
            matched=comp_result.total_clauses_compared,
        )

    except Exception as e:
        comparison.status = "failed"
        comparison.error_message = str(e)
        job.status = "failed"
        job.error_message = str(e)
        logger.error("comparison_failed", error=str(e))

    session.add(comparison)
    session.add(job)
    await session.flush()

    return {
        "comparison_id": comparison.id,
        "job_id": job.id,
        "status": comparison.status,
        "message": (
            "Comparison completed successfully."
            if comparison.status == "completed"
            else f"Comparison failed: {comparison.error_message}"
        ),
    }


@router.get("/compare/{comparison_id}", response_model=ComparisonResponse)
async def get_comparison(
    comparison_id: str,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Get the results of a completed comparison."""
    from sqlalchemy import select

    from app.models.comparison import Comparison
    from app.models.contract import Contract

    result = await session.execute(
        select(Comparison).where(Comparison.id == comparison_id)
    )
    comparison = result.scalar_one_or_none()
    if not comparison:
        raise ContractNotFoundError(f"Comparison {comparison_id} not found")

    if comparison.status != "completed":
        return ComparisonResponse(
            comparison_id=comparison.id,
            contract_a_id=comparison.contract_a_id,
            contract_b_id=comparison.contract_b_id,
            contract_a_filename="",
            contract_b_filename="",
            matched_clauses=[],
            missing_in_a=[],
            missing_in_b=[],
            risk_assessments=[],
            overall_risk_level=comparison.overall_risk_level or "low",
            overall_risk_score=comparison.overall_risk_score or 0.0,
            total_clauses_compared=comparison.total_clauses_compared or 0,
            significant_changes=comparison.significant_changes or 0,
            processing_time_ms=0.0,
        )

    # Return cached results
    cached = comparison.results_json or {}

    # Get filenames
    for cid, key in [
        (comparison.contract_a_id, "contract_a_filename"),
        (comparison.contract_b_id, "contract_b_filename"),
    ]:
        r = await session.execute(select(Contract.filename).where(Contract.id == cid))
        cached[key] = r.scalar() or "Unknown"

    cached["comparison_id"] = comparison.id
    cached["contract_a_id"] = comparison.contract_a_id
    cached["contract_b_id"] = comparison.contract_b_id
    return ComparisonResponse(**cached)


@router.get("/risk/{contract_id}", response_model=RiskSummary)
async def get_risk_summary(
    contract_id: str,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Get risk summary for a single contract."""
    from app.services.comparison import comparison_service

    return await comparison_service.get_risk_summary(contract_id, session)
