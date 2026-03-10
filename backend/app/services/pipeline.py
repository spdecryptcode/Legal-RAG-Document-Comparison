"""Pipeline orchestrator for synchronous (non-Celery) processing.

Useful for:
- CLI-based ingestion (scripts, testing)
- Direct processing without Celery (small deployments)
- Integration tests
"""

import time

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.storage import storage_client
from app.config import get_settings
from app.models.clause import Clause
from app.models.contract import Contract
from app.services.embeddings import embedding_service
from app.services.ingestion import ingestion_service
from app.services.segmentation import segmentation_service

logger = structlog.get_logger(__name__)
settings = get_settings()


async def run_ingestion_pipeline(
    contract: Contract,
    session: AsyncSession,
    progress_callback=None,
) -> dict:
    """Run the full ingestion pipeline synchronously.

    Args:
        contract: Contract model instance (must have storage_path, file_type)
        session: Active async DB session
        progress_callback: Optional callable(phase: str, progress: float)

    Returns:
        dict with pipeline results (page_count, clauses_count, etc.)
    """
    start = time.monotonic()
    contract_id = contract.id

    def _report(phase: str, progress: float):
        if progress_callback:
            progress_callback(phase, progress)
        logger.info("pipeline_progress", contract_id=contract_id, phase=phase, progress=progress)

    _report("downloading", 0.05)

    # ── Download from storage ────────────────────────────────────
    raw_bytes = await storage_client.download_file(
        bucket=settings.minio_bucket_uploads,
        key=contract.storage_path,
    )

    # ── Extract text ─────────────────────────────────────────────
    _report("extracting", 0.1)
    contract.status = "extracting"
    session.add(contract)
    await session.flush()

    extracted = ingestion_service.extract_text(raw_bytes, contract.file_type)
    text = extracted["text"]
    page_count = extracted.get("page_count", 0)
    metadata = extracted.get("metadata", {})

    contract.extracted_text = text
    contract.page_count = page_count
    contract.metadata_json = metadata
    session.add(contract)
    await session.flush()

    _report("extracting_done", 0.3)

    # ── Segment into clauses ─────────────────────────────────────
    contract.status = "segmenting"
    session.add(contract)
    await session.flush()

    _report("segmenting", 0.35)

    page_offsets = extracted.get("pages")
    paragraphs = extracted.get("paragraphs")
    segments = segmentation_service.segment(text, pages=page_offsets, paragraphs=paragraphs)

    clause_records = []
    for idx, seg in enumerate(segments):
        clause = Clause(
            contract_id=contract_id,
            clause_type=seg.clause_type,
            clause_label=seg.clause_label or f"Clause {idx + 1}",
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
    _report("segmenting_done", 0.6)

    # ── Generate embeddings & store in Qdrant ────────────────────
    contract.status = "embedding"
    session.add(contract)
    await session.flush()

    _report("embedding", 0.65)

    await embedding_service.embed_and_store_clauses(
        clauses=clause_records,
        contract_id=contract_id,
        contract_filename=contract.filename,
    )

    _report("embedding_done", 0.9)

    # ── Mark complete ────────────────────────────────────────────
    contract.status = "ready"
    session.add(contract)
    await session.commit()

    duration_s = time.monotonic() - start
    _report("completed", 1.0)

    result = {
        "contract_id": contract_id,
        "filename": contract.filename,
        "page_count": page_count,
        "clauses_count": len(clause_records),
        "duration_s": round(duration_s, 2),
        "status": "ready",
    }

    logger.info(
        "pipeline_completed",
        **result,
    )

    return result
