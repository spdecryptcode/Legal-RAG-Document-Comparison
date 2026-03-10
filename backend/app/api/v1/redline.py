"""Redline generation endpoints."""

import asyncio
import json
import uuid

import structlog
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_required_user
from app.models.user import User
from app.schemas.redline import RedlineRequest, RedlineResponse
from app.utils.exceptions import ContractNotFoundError

logger = structlog.get_logger(__name__)

router = APIRouter()


async def _run_redline_background(
    comparison_id: str,
    contract_a_id: str,
    contract_b_id: str,
    redline_id: str,
    job_id: str,
    clause_types_filter: list[str] | None,
):
    """Background task that runs LLM redline generation."""
    from sqlalchemy import update

    from app.db.session import async_session_factory
    from app.models.comparison import Redline
    from app.models.job import Job
    from app.services.redlining import redlining_service

    try:
        async with async_session_factory() as session:
            result = await redlining_service.generate_redlines(
                comparison_id=comparison_id,
                contract_a_id=contract_a_id,
                contract_b_id=contract_b_id,
                focus_clause_types=clause_types_filter,
                session=session,
                redline_id=redline_id,
            )

            # Update job status
            await session.execute(
                update(Job)
                .where(Job.id == job_id)
                .values(status="completed")
            )
            await session.commit()

            logger.info(
                "redline_completed",
                redline_id=result.redline_id,
                total_changes=result.total_changes,
            )
    except Exception as e:
        logger.error("redline_background_failed", error=str(e))
        try:
            async with async_session_factory() as session:
                await session.execute(
                    update(Job)
                    .where(Job.id == job_id)
                    .values(status="failed", error_message=str(e)[:500])
                )
                await session.execute(
                    update(Redline)
                    .where(Redline.id == redline_id)
                    .values(status="failed", error_message=str(e)[:500])
                )
                await session.commit()
        except Exception:
            logger.exception("redline_error_update_failed")


@router.post("", status_code=202)
async def generate_redline(
    request: RedlineRequest,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Start async redline generation. Returns redline_id to poll for results."""
    from sqlalchemy import select

    from app.models.comparison import Comparison, Redline
    from app.models.job import Job

    # Verify comparison exists and is complete
    result = await session.execute(
        select(Comparison).where(Comparison.id == request.comparison_id)
    )
    comparison = result.scalar_one_or_none()
    if not comparison:
        raise ContractNotFoundError(
            f"Comparison {request.comparison_id} not found"
        )
    if comparison.status != "completed":
        raise ContractNotFoundError(
            f"Comparison not yet completed (status: {comparison.status})"
        )

    # Check if there's already a completed redline for this comparison
    existing = await session.execute(
        select(Redline).where(
            Redline.comparison_id == request.comparison_id,
            Redline.status == "completed",
        )
    )
    existing_redline = existing.scalars().first()
    if existing_redline:
        return {
            "redline_id": existing_redline.id,
            "status": "completed",
            "message": "Redline already exists",
        }

    # Also check for in-progress
    in_progress = await session.execute(
        select(Redline).where(
            Redline.comparison_id == request.comparison_id,
            Redline.status == "processing",
        )
    )
    processing_redline = in_progress.scalars().first()
    if processing_redline:
        return {
            "redline_id": processing_redline.id,
            "status": "processing",
            "message": "Redline generation already in progress",
        }

    # Create redline record with "processing" status
    redline_id = str(uuid.uuid4())
    redline = Redline(
        id=redline_id,
        comparison_id=comparison.id,
        contract_a_id=comparison.contract_a_id,
        contract_b_id=comparison.contract_b_id,
        status="processing",
        total_changes=0,
    )
    session.add(redline)

    # Create job record
    job = Job(
        task_type="redline",
        status="in_progress",
        entity_id=request.comparison_id,
        requested_by=user.id,
    )
    session.add(job)
    await session.commit()  # Commit before background task so records exist

    clause_types_filter = (
        [ct.value for ct in request.clause_types]
        if request.clause_types
        else None
    )

    # Launch background task
    asyncio.create_task(
        _run_redline_background(
            comparison_id=comparison.id,
            contract_a_id=comparison.contract_a_id,
            contract_b_id=comparison.contract_b_id,
            redline_id=redline_id,
            job_id=job.id,
            clause_types_filter=clause_types_filter,
        )
    )

    logger.info("redline_started", redline_id=redline_id)

    return {
        "redline_id": redline_id,
        "status": "processing",
        "message": "Redline generation started. Poll GET /redline/{redline_id} for results.",
    }


@router.get("/{redline_id}")
async def get_redline(
    redline_id: str,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Get redline results. Returns status if still processing."""
    from sqlalchemy import select

    from app.models.comparison import Redline

    result = await session.execute(
        select(Redline).where(Redline.id == redline_id)
    )
    redline = result.scalar_one_or_none()
    if not redline:
        raise ContractNotFoundError(f"Redline {redline_id} not found")

    # If still processing or failed, return status only
    if redline.status == "processing":
        return {
            "redline_id": redline.id,
            "comparison_id": redline.comparison_id,
            "status": "processing",
        }
    if redline.status == "failed":
        return {
            "redline_id": redline.id,
            "comparison_id": redline.comparison_id,
            "status": "failed",
            "error_message": redline.error_message,
        }

    # Completed — return full data
    cached = redline.changes_json or []

    # Fetch contract filenames
    from app.models.contract import Contract
    a_name = b_name = None
    if redline.contract_a_id:
        a = await session.get(Contract, redline.contract_a_id)
        a_name = a.filename if a else None
    if redline.contract_b_id:
        b = await session.get(Contract, redline.contract_b_id)
        b_name = b.filename if b else None

    return RedlineResponse(
        redline_id=redline.id,
        comparison_id=redline.comparison_id,
        contract_a_id=redline.contract_a_id or "",
        contract_b_id=redline.contract_b_id or "",
        contract_a_filename=a_name,
        contract_b_filename=b_name,
        changes=cached,
        total_changes=redline.total_changes or 0,
        additions=redline.additions or 0,
        deletions=redline.deletions or 0,
        modifications=redline.modifications or 0,
        overall_risk_level=redline.overall_risk_level or "low",
        processing_time_ms=0.0,
    )


@router.get("/{redline_id}/stream")
async def stream_redline(
    redline_id: str,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Stream redline progress via Server-Sent Events (SSE).

    Sends periodic status updates while the redline is processing.
    When complete, sends the final result and closes.
    """
    from sqlalchemy import select
    from app.models.comparison import Redline

    async def event_generator():
        while True:
            async with async_session_factory() as poll_session:
                result = await poll_session.execute(
                    select(Redline).where(Redline.id == redline_id)
                )
                redline = result.scalar_one_or_none()

            if not redline:
                yield f"event: error\ndata: {json.dumps({'error': 'Redline not found'})}\n\n"
                return

            if redline.status == "processing":
                yield f"event: progress\ndata: {json.dumps({'status': 'processing', 'redline_id': redline_id})}\n\n"
                await asyncio.sleep(3)
                continue

            if redline.status == "failed":
                yield f"event: error\ndata: {json.dumps({'status': 'failed', 'error': redline.error_message or 'Unknown error'})}\n\n"
                return

            # Completed
            yield f"event: complete\ndata: {json.dumps({'status': 'completed', 'redline_id': redline_id, 'total_changes': redline.total_changes or 0})}\n\n"
            return

    from app.db.session import async_session_factory

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
