"""Celery tasks for async processing.

Three main tasks:
- process_contract_task: Full ingestion pipeline (extract → segment → embed)
- compare_contracts_task: Compare two contracts clause-by-clause
- generate_redline_task: Generate LLM-powered redline suggestions
"""

import asyncio
from datetime import datetime, timezone

import structlog

from app.workers.celery_app import celery_app

logger = structlog.get_logger(__name__)


def _get_sync_loop() -> asyncio.AbstractEventLoop:
    """Get or create an event loop for running async code in Celery workers."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop


def _run_async(coro):
    """Run async function synchronously in Celery worker."""
    loop = _get_sync_loop()
    return loop.run_until_complete(coro)


async def _update_job_status(
    celery_task_id: str,
    status: str,
    progress: float = 0.0,
    error_message: str | None = None,
) -> None:
    """Update job record by Celery task ID."""
    from sqlalchemy import select, update

    from app.db.session import async_session_factory
    from app.models.job import Job

    async with async_session_factory() as session:
        stmt = (
            update(Job)
            .where(Job.celery_task_id == celery_task_id)
            .values(
                status=status,
                progress=progress,
                error_message=error_message,
                **(
                    {"started_at": datetime.now(timezone.utc)}
                    if status == "in_progress"
                    else {}
                ),
                **(
                    {"completed_at": datetime.now(timezone.utc)}
                    if status in ("completed", "failed")
                    else {}
                ),
            )
        )
        await session.execute(stmt)
        await session.commit()


async def _update_contract_status(
    contract_id: str,
    status: str,
    error_message: str | None = None,
    **extra_fields,
) -> None:
    """Update contract processing status."""
    from sqlalchemy import update

    from app.db.session import async_session_factory
    from app.models.contract import Contract

    values = {"status": status}
    if error_message:
        values["error_message"] = error_message
    values.update(extra_fields)

    async with async_session_factory() as session:
        stmt = update(Contract).where(Contract.id == contract_id).values(**values)
        await session.execute(stmt)
        await session.commit()


# ═══════════════════════════════════════════════════════════════════
# Task 1: Contract Ingestion Pipeline
# ═══════════════════════════════════════════════════════════════════


@celery_app.task(
    name="app.workers.tasks.process_contract_task",
    bind=True,
    max_retries=2,
    default_retry_delay=60,
    acks_late=True,
)
def process_contract_task(self, contract_id: str) -> dict:
    """Full ingestion pipeline: download → extract → segment → embed.

    Updates contract status through each phase:
    uploaded → extracting → segmenting → embedding → ready (or failed)
    """
    logger.info("ingestion_task_started", contract_id=contract_id, task_id=self.request.id)

    try:
        result = _run_async(_process_contract_pipeline(self, contract_id))
        return result
    except Exception as exc:
        logger.exception("ingestion_task_failed", contract_id=contract_id)
        _run_async(_update_contract_status(contract_id, "failed", str(exc)))
        _run_async(
            _update_job_status(self.request.id, "failed", error_message=str(exc))
        )
        raise self.retry(exc=exc) if self.request.retries < self.max_retries else exc


async def _process_contract_pipeline(task, contract_id: str) -> dict:
    """Async implementation of the ingestion pipeline."""
    from sqlalchemy import select

    from app.clients.storage import storage_client
    from app.config import get_settings
    from app.db.session import async_session_factory
    from app.models.clause import Clause
    from app.models.contract import Contract
    from app.services.embeddings import embedding_service
    from app.services.ingestion import ingestion_service
    from app.services.segmentation import segmentation_service

    settings = get_settings()
    await _update_job_status(task.request.id, "in_progress", progress=0.0)

    async with async_session_factory() as session:
        # Fetch contract
        result = await session.execute(
            select(Contract).where(Contract.id == contract_id)
        )
        contract = result.scalar_one_or_none()
        if not contract:
            raise ValueError(f"Contract {contract_id} not found")

        # ── Phase 1: Extract text ────────────────────────────────
        await _update_contract_status(contract_id, "extracting")
        await _update_job_status(task.request.id, "in_progress", progress=0.1)

        raw_bytes = await storage_client.download_file(
            bucket=settings.minio_bucket_uploads,
            key=contract.storage_path,
        )

        extracted = ingestion_service.extract_text(
            raw_bytes, contract.file_type
        )
        text = extracted["text"]
        page_count = extracted.get("page_count", 0)
        metadata = extracted.get("metadata", {})

        # Save extracted text
        contract.extracted_text = text
        contract.page_count = page_count
        contract.metadata_json = metadata
        session.add(contract)
        await session.flush()

        await _update_job_status(task.request.id, "in_progress", progress=0.3)

        # ── Phase 2: Segment into clauses ────────────────────────
        await _update_contract_status(contract_id, "segmenting")

        page_offsets = extracted.get("page_offsets", [])
        segments = segmentation_service.segment(
            text, contract.file_type, page_offsets
        )

        # Create clause records
        clause_records = []
        for seg in segments:
            clause = Clause(
                contract_id=contract_id,
                clause_type=seg.clause_type,
                clause_label=seg.heading or f"Clause {seg.index + 1}",
                text=seg.text,
                start_char=seg.start_char,
                end_char=seg.end_char,
                page_number=seg.page_number,
                heading_confidence=seg.heading_confidence,
                classification_confidence=seg.classification_confidence,
            )
            clause_records.append(clause)
            session.add(clause)

        await session.flush()

        await _update_job_status(task.request.id, "in_progress", progress=0.6)

        # ── Phase 3: Generate embeddings & store in Qdrant ───────
        await _update_contract_status(contract_id, "embedding")

        await embedding_service.embed_and_store_clauses(
            clauses=clause_records,
            contract_id=contract_id,
            contract_filename=contract.filename,
        )

        await _update_job_status(task.request.id, "in_progress", progress=0.9)

        # ── Phase 4: Mark complete ───────────────────────────────
        contract.status = "ready"
        session.add(contract)
        await session.commit()

        await _update_job_status(
            task.request.id,
            "completed",
            progress=1.0,
        )

        result_data = {
            "contract_id": contract_id,
            "filename": contract.filename,
            "page_count": page_count,
            "clauses_count": len(clause_records),
            "status": "ready",
        }

        logger.info(
            "ingestion_task_completed",
            contract_id=contract_id,
            clauses=len(clause_records),
            pages=page_count,
        )

        return result_data


# ═══════════════════════════════════════════════════════════════════
# Task 2: Contract Comparison
# ═══════════════════════════════════════════════════════════════════


@celery_app.task(
    name="app.workers.tasks.compare_contracts_task",
    bind=True,
    max_retries=1,
    default_retry_delay=30,
    acks_late=True,
)
def compare_contracts_task(
    self,
    comparison_id: str,
    clause_types: list[str] | None = None,
) -> dict:
    """Compare two contracts and perform risk assessment."""
    logger.info(
        "comparison_task_started",
        comparison_id=comparison_id,
        task_id=self.request.id,
    )

    try:
        result = _run_async(
            _compare_pipeline(self, comparison_id, clause_types)
        )
        return result
    except Exception as exc:
        logger.exception("comparison_task_failed", comparison_id=comparison_id)
        _run_async(
            _update_job_status(self.request.id, "failed", error_message=str(exc))
        )
        raise


async def _compare_pipeline(
    task, comparison_id: str, clause_types: list[str] | None
) -> dict:
    """Async implementation of comparison pipeline."""
    from sqlalchemy import select, update

    from app.db.session import async_session_factory
    from app.models.comparison import Comparison
    from app.services.comparison import comparison_service

    await _update_job_status(task.request.id, "in_progress", progress=0.0)

    async with async_session_factory() as session:
        # Fetch comparison record
        result = await session.execute(
            select(Comparison).where(Comparison.id == comparison_id)
        )
        comparison = result.scalar_one_or_none()
        if not comparison:
            raise ValueError(f"Comparison {comparison_id} not found")

        # Update status
        comparison.status = "in_progress"
        session.add(comparison)
        await session.flush()

        await _update_job_status(task.request.id, "in_progress", progress=0.2)

        # Run comparison
        try:
            comp_result = await comparison_service.compare_contracts(
                contract_a_id=comparison.contract_a_id,
                contract_b_id=comparison.contract_b_id,
                clause_types_filter=clause_types,
                session=session,
            )
        except Exception as exc:
            comparison.status = "failed"
            comparison.error_message = str(exc)
            session.add(comparison)
            await session.commit()
            raise

        await _update_job_status(task.request.id, "in_progress", progress=0.8)

        # Save results
        comp_result.comparison_id = comparison_id

        comparison.status = "completed"
        comparison.overall_risk_level = comp_result.overall_risk_level.value
        comparison.overall_risk_score = comp_result.overall_risk_score
        comparison.total_clauses_compared = comp_result.total_clauses_compared
        comparison.significant_changes = comp_result.significant_changes
        comparison.results_json = comp_result.model_dump(mode="json")

        session.add(comparison)
        await session.commit()

        await _update_job_status(task.request.id, "completed", progress=1.0)

        logger.info(
            "comparison_task_completed",
            comparison_id=comparison_id,
            risk_level=comp_result.overall_risk_level.value,
            matched=comp_result.total_clauses_compared,
        )

        return {
            "comparison_id": comparison_id,
            "status": "completed",
            "risk_level": comp_result.overall_risk_level.value,
            "total_clauses": comp_result.total_clauses_compared,
            "significant_changes": comp_result.significant_changes,
        }


# ═══════════════════════════════════════════════════════════════════
# Task 3: Redline Generation
# ═══════════════════════════════════════════════════════════════════


@celery_app.task(
    name="app.workers.tasks.generate_redline_task",
    bind=True,
    max_retries=1,
    default_retry_delay=30,
    acks_late=True,
)
def generate_redline_task(
    self,
    redline_id: str,
    include_suggestions: bool = True,
) -> dict:
    """Generate LLM-powered redline suggestions for a comparison."""
    logger.info(
        "redline_task_started",
        redline_id=redline_id,
        task_id=self.request.id,
    )

    try:
        result = _run_async(
            _redline_pipeline(self, redline_id, include_suggestions)
        )
        return result
    except Exception as exc:
        logger.exception("redline_task_failed", redline_id=redline_id)
        _run_async(
            _update_job_status(self.request.id, "failed", error_message=str(exc))
        )
        raise


async def _redline_pipeline(
    task, redline_id: str, include_suggestions: bool
) -> dict:
    """Async implementation of redline generation."""
    from sqlalchemy import select, update

    from app.db.session import async_session_factory
    from app.models.comparison import Comparison, Redline
    from app.services.redlining import redlining_service

    await _update_job_status(task.request.id, "in_progress", progress=0.0)

    async with async_session_factory() as session:
        # Fetch redline and its comparison
        result = await session.execute(
            select(Redline).where(Redline.id == redline_id)
        )
        redline = result.scalar_one_or_none()
        if not redline:
            raise ValueError(f"Redline {redline_id} not found")

        # Fetch comparison for contract IDs
        comp_result = await session.execute(
            select(Comparison).where(Comparison.id == redline.comparison_id)
        )
        comparison = comp_result.scalar_one_or_none()
        if not comparison:
            raise ValueError(f"Comparison {redline.comparison_id} not found")

        # Update status
        redline.status = "in_progress"
        session.add(redline)
        await session.flush()

        await _update_job_status(task.request.id, "in_progress", progress=0.2)

        # Generate redlines
        try:
            redline_result = await redlining_service.generate_redlines(
                comparison_id=redline.comparison_id,
                contract_a_id=comparison.contract_a_id,
                contract_b_id=comparison.contract_b_id,
                focus_clause_types=None,  # All types
                session=session,
            )
        except Exception as exc:
            redline.status = "failed"
            redline.error_message = str(exc)
            session.add(redline)
            await session.commit()
            raise

        await _update_job_status(task.request.id, "in_progress", progress=0.9)

        # Update redline record (redlining_service already saved, but update status)
        redline.status = "completed"
        redline.total_changes = redline_result.total_changes
        session.add(redline)
        await session.commit()

        await _update_job_status(task.request.id, "completed", progress=1.0)

        logger.info(
            "redline_task_completed",
            redline_id=redline_id,
            total_changes=redline_result.total_changes,
        )

        return {
            "redline_id": redline_id,
            "status": "completed",
            "total_changes": redline_result.total_changes,
        }
