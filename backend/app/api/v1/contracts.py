"""Contract upload, listing, and management endpoints."""

import os

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_required_user, rate_limit
from app.clients.storage import storage_client
from app.clients.vector import vector_client
from app.config import settings
from app.models.clause import Clause
from app.models.contract import Contract
from app.models.user import User
from app.schemas.contracts import (
    ClauseResponse,
    ContractDeleteResponse,
    ContractDetail,
    ContractListResponse,
    ContractSummary,
    ContractUploadResponse,
)
from app.utils.exceptions import (
    ContractNotFoundError,
    DuplicateContractError,
    FileTooLargeError,
    UnsupportedFileTypeError,
)
from app.utils.hashing import content_hash

router = APIRouter()


@router.post(
    "/upload",
    response_model=ContractUploadResponse,
    status_code=201,
    dependencies=[Depends(rate_limit)],
)
async def upload_contract(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Upload a contract document for processing."""
    # Validate file type
    ext = os.path.splitext(file.filename or "")[1].lower()
    allowed = [e.strip() for e in settings.allowed_extensions.split(",")]
    if ext not in allowed:
        raise UnsupportedFileTypeError(
            f"File type '{ext}' not supported. Allowed: {allowed}"
        )

    # Read file content
    content = await file.read()

    # Validate file size
    if len(content) > settings.max_upload_size_mb * 1024 * 1024:
        raise FileTooLargeError(
            f"File size exceeds {settings.max_upload_size_mb}MB limit"
        )

    # Check for duplicates
    file_hash = content_hash(content)
    existing = await session.execute(
        select(Contract).where(Contract.content_hash == file_hash)
    )
    if existing.scalar_one_or_none():
        raise DuplicateContractError(
            "A contract with identical content already exists"
        )

    # Upload to storage (MinIO or local fallback)
    storage_key = f"{file_hash}/{file.filename}"
    try:
        await storage_client.upload_file(
            bucket=settings.minio_bucket_uploads,
            key=storage_key,
            data=content,
            content_type=file.content_type or "application/octet-stream",
        )
    except Exception:
        # MinIO unavailable — save to local data directory
        import pathlib
        local_dir = pathlib.Path("data/uploads") / file_hash
        local_dir.mkdir(parents=True, exist_ok=True)
        (local_dir / (file.filename or "file")).write_bytes(content)

    # Create DB record
    contract = Contract(
        filename=file.filename or "unknown",
        file_type=ext.lstrip("."),
        file_size_bytes=len(content),
        content_hash=file_hash,
        storage_path=storage_key,
        status="uploaded",
        uploaded_by=user.id,
    )
    session.add(contract)
    await session.flush()

    # Inline processing: extract text, segment clauses, and embed into Qdrant
    from app.models.job import Job
    from app.services.embeddings import embedding_service
    from app.services.ingestion import ingestion_service
    from app.services.segmentation import segmentation_service

    job = Job(
        task_type="ingestion",
        status="in_progress",
        entity_id=contract.id,
        requested_by=user.id,
    )
    session.add(job)
    await session.flush()

    try:
        extracted = ingestion_service.extract_text(content, ext.lstrip("."))
        contract.extracted_text = extracted["text"]
        contract.page_count = extracted.get("page_count")
        contract.metadata_json = extracted.get("metadata", {})
        contract.status = "segmenting"
        session.add(contract)
        await session.flush()

        pages = extracted.get("pages")
        paragraphs = extracted.get("paragraphs")
        segments = segmentation_service.segment(
            extracted["text"], pages=pages, paragraphs=paragraphs
        )

        clause_records = []
        for seg in segments:
            clause = Clause(
                contract_id=contract.id,
                clause_type=seg.clause_type,
                clause_label=(seg.clause_label or "")[:500],
                text=seg.text,
                start_char=seg.start_char,
                end_char=seg.end_char,
                page_number=seg.page_number,
                heading_confidence=seg.heading_confidence,
                classification_confidence=seg.classification_confidence,
            )
            session.add(clause)
            clause_records.append(clause)

        # Flush to generate clause IDs before embedding
        await session.flush()

        # Generate embeddings and store in Qdrant
        contract.status = "embedding"
        session.add(contract)
        await session.flush()

        try:
            await embedding_service.embed_and_store_clauses(
                clauses=clause_records,
                contract_id=str(contract.id),
                contract_filename=contract.filename,
            )
        except Exception as embed_err:
            # Log but don't fail the upload — clauses are still in DB
            import structlog
            structlog.get_logger(__name__).warning(
                "embedding_failed_during_upload",
                contract_id=str(contract.id),
                error=str(embed_err),
            )

        contract.status = "ready"
        job.status = "completed"
    except Exception as proc_err:
        contract.status = "failed"
        contract.error_message = str(proc_err)
        job.status = "failed"
        job.error_message = str(proc_err)

    session.add(contract)
    session.add(job)
    await session.flush()

    return ContractUploadResponse(
        id=contract.id,
        filename=contract.filename,
        status=contract.status,
        job_id=job.id,
    )


@router.get("", response_model=ContractListResponse)
async def list_contracts(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """List all contracts with pagination."""
    query = select(Contract)
    count_query = select(func.count(Contract.id))

    if status:
        query = query.where(Contract.status == status)
        count_query = count_query.where(Contract.status == status)

    # Get total count
    total_result = await session.execute(count_query)
    total = total_result.scalar() or 0

    # Get page
    query = query.order_by(Contract.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await session.execute(query)
    contracts = result.scalars().all()

    items = [
        ContractSummary(
            id=c.id,
            filename=c.filename,
            file_type=c.file_type,
            file_size_bytes=c.file_size_bytes,
            status=c.status,
            page_count=c.page_count,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in contracts
    ]

    return ContractListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size,
    )


@router.get("/{contract_id}", response_model=ContractDetail)
async def get_contract(
    contract_id: str,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Get contract details including clauses."""
    result = await session.execute(
        select(Contract).where(Contract.id == contract_id)
    )
    contract = result.scalar_one_or_none()
    if not contract:
        raise ContractNotFoundError(f"Contract {contract_id} not found")

    # Get clauses
    clause_result = await session.execute(
        select(Clause)
        .where(Clause.contract_id == contract_id)
        .order_by(Clause.start_char)
    )
    clauses = clause_result.scalars().all()

    clause_responses = [
        ClauseResponse(
            id=c.id,
            contract_id=c.contract_id,
            clause_type=c.clause_type,
            clause_label=c.clause_label,
            text=c.text,
            section_number=c.section_number,
            page_number=c.page_number,
            start_char=c.start_char,
            end_char=c.end_char,
            confidence=c.classification_confidence,
            risk_level=c.risk_level,
            risk_keywords_found=c.risk_keywords_found or [],
            created_at=c.created_at,
        )
        for c in clauses
    ]

    return ContractDetail(
        id=contract.id,
        filename=contract.filename,
        file_type=contract.file_type,
        file_size_bytes=contract.file_size_bytes,
        status=contract.status,
        page_count=contract.page_count,
        clause_count=len(clause_responses),
        content_hash=contract.content_hash,
        storage_path=contract.storage_path,
        extracted_text_preview=(
            contract.extracted_text[:500] if contract.extracted_text else None
        ),
        metadata=contract.metadata_json,
        clauses=clause_responses,
        created_at=contract.created_at,
        updated_at=contract.updated_at,
    )


@router.delete("/{contract_id}", response_model=ContractDeleteResponse)
async def delete_contract(
    contract_id: str,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """Delete a contract and all associated data."""
    result = await session.execute(
        select(Contract).where(Contract.id == contract_id)
    )
    contract = result.scalar_one_or_none()
    if not contract:
        raise ContractNotFoundError(f"Contract {contract_id} not found")

    # Delete from Qdrant
    try:
        vector_client.delete_by_contract(contract_id)
    except Exception:
        pass  # Graceful degradation

    # Delete from MinIO
    try:
        await storage_client.delete_file(
            settings.minio_bucket_uploads, contract.storage_path
        )
    except Exception:
        pass

    # Delete from DB (cascades to clauses, risk_assessments)
    await session.delete(contract)

    return ContractDeleteResponse(id=contract_id)


@router.get("/{contract_id}/clauses", response_model=list[ClauseResponse])
async def list_clauses(
    contract_id: str,
    clause_type: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_required_user),
):
    """List all clauses for a contract."""
    # Verify contract exists
    contract_result = await session.execute(
        select(Contract.id).where(Contract.id == contract_id)
    )
    if not contract_result.scalar_one_or_none():
        raise ContractNotFoundError(f"Contract {contract_id} not found")

    query = select(Clause).where(Clause.contract_id == contract_id)
    if clause_type:
        query = query.where(Clause.clause_type == clause_type)
    query = query.order_by(Clause.start_char)

    result = await session.execute(query)
    clauses = result.scalars().all()

    return [
        ClauseResponse(
            id=c.id,
            contract_id=c.contract_id,
            clause_type=c.clause_type,
            clause_label=c.clause_label,
            text=c.text,
            section_number=c.section_number,
            page_number=c.page_number,
            start_char=c.start_char,
            end_char=c.end_char,
            confidence=c.classification_confidence,
            risk_level=c.risk_level,
            risk_keywords_found=c.risk_keywords_found or [],
            created_at=c.created_at,
        )
        for c in clauses
    ]
