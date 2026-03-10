"""Job (async task) schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import JobStatus


class JobResponse(BaseModel):
    """Async job status response."""

    id: str
    task_type: str = Field(description="e.g., 'ingestion', 'comparison', 'redline'")
    status: JobStatus
    progress: float = Field(
        default=0.0, ge=0.0, le=100.0, description="Progress percentage"
    )
    result: dict | None = Field(None, description="Task result when completed")
    error: str | None = Field(None, description="Error message if failed")
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class JobListResponse(BaseModel):
    """Paginated list of jobs."""

    items: list[JobResponse]
    total: int
    page: int
    page_size: int
