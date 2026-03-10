"""Job status endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_required_user
from app.models.job import Job
from app.models.user import User
from app.schemas.jobs import JobListResponse, JobResponse
from app.utils.exceptions import JobNotFoundError

router = APIRouter()


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: str,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Get the status of a processing job."""
    result = await session.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise JobNotFoundError(f"Job {job_id} not found")

    return JobResponse(
        id=job.id,
        task_type=job.task_type,
        status=job.status,
        progress=job.progress,
        result=job.result_json,
        error=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
    )


@router.get("", response_model=JobListResponse)
async def list_jobs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    task_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """List jobs with pagination and optional filters."""
    query = select(Job)
    count_query = select(func.count(Job.id))

    if task_type:
        query = query.where(Job.task_type == task_type)
        count_query = count_query.where(Job.task_type == task_type)
    if status:
        query = query.where(Job.status == status)
        count_query = count_query.where(Job.status == status)

    total_result = await session.execute(count_query)
    total = total_result.scalar() or 0

    query = query.order_by(Job.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await session.execute(query)
    jobs = result.scalars().all()

    return JobListResponse(
        items=[
            JobResponse(
                id=j.id,
                task_type=j.task_type,
                status=j.status,
                progress=j.progress,
                result=j.result_json,
                error=j.error_message,
                created_at=j.created_at,
                started_at=j.started_at,
                completed_at=j.completed_at,
            )
            for j in jobs
        ],
        total=total,
        page=page,
        page_size=page_size,
    )
