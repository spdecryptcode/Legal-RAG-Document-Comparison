"""Export endpoints for redline documents."""

import os
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_required_user
from app.models.user import User
from app.schemas.redline import ExportRequest, ExportResponse
from app.utils.exceptions import ContractNotFoundError

router = APIRouter()

EXPORT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "exports")


@router.post("", response_model=ExportResponse, status_code=201)
async def export_redline(
    request: ExportRequest,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Export a redline document in the specified format."""
    from sqlalchemy import select

    from app.models.comparison import Redline

    # Verify redline exists and is complete
    result = await session.execute(
        select(Redline).where(Redline.id == request.redline_id)
    )
    redline = result.scalar_one_or_none()
    if not redline:
        raise ContractNotFoundError(f"Redline {request.redline_id} not found")
    if redline.status != "completed":
        raise ContractNotFoundError(
            f"Redline not yet completed (status: {redline.status})"
        )

    # Generate export content
    from app.services.redlining import redlining_service

    content, content_type, ext = await redlining_service.export_redline_local(
        redline_id=request.redline_id,
        export_format=request.format,
        session=session,
    )

    # Save file locally
    os.makedirs(EXPORT_DIR, exist_ok=True)
    export_id = str(uuid.uuid4())
    filename = f"redline_{request.redline_id[:8]}.{ext}"
    filepath = os.path.join(EXPORT_DIR, f"{export_id}_{filename}")

    with open(filepath, "wb") as f:
        f.write(content)

    return ExportResponse(
        export_id=export_id,
        redline_id=request.redline_id,
        format=request.format,
        filename=filename,
        download_url=f"/api/v1/export/download/{export_id}_{filename}",
    )


@router.get("/download/{filename}")
async def download_export(filename: str):
    """Download an exported file."""
    filepath = os.path.join(EXPORT_DIR, filename)
    if not os.path.exists(filepath):
        raise ContractNotFoundError("Export file not found")
    return FileResponse(filepath, filename=filename.split("_", 1)[-1] if "_" in filename else filename)
