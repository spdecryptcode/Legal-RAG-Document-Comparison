"""Re-segment existing contracts so DOCX and PDF have consistent clause granularity.

Drops old clauses, re-runs segmentation, re-embeds into Qdrant.
"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__) + "/..")

async def main():
    from sqlalchemy import delete, select
    from app.db.session import async_session_factory
    from app.models.contract import Contract
    from app.models.clause import Clause
    from app.services.ingestion import ingestion_service
    from app.services.segmentation import segmentation_service
    from app.services.embeddings import embedding_service
    from app.clients.storage import storage_client
    from app.config import get_settings

    settings = get_settings()

    async with async_session_factory() as session:
        # Get all contracts
        result = await session.execute(select(Contract).order_by(Contract.created_at))
        contracts = result.scalars().all()
        print(f"Found {len(contracts)} contracts to re-process")

        for contract in contracts:
            print(f"\n{'='*60}")
            print(f"Contract: {contract.filename} ({str(contract.id)[:8]})")
            print(f"  Type: {contract.file_type}, Status: {contract.status}")

            # Count old clauses
            old_count_result = await session.execute(
                select(Clause.id).where(Clause.contract_id == contract.id)
            )
            old_count = len(old_count_result.all())
            print(f"  Old clause count: {old_count}")

            # Delete old clauses
            await session.execute(
                delete(Clause).where(Clause.contract_id == contract.id)
            )
            await session.flush()

            # Re-extract text if not already stored
            if not contract.extracted_text:
                print("  Skipping — no extracted text stored")
                continue

            # Re-segment
            text = contract.extracted_text

            # For DOCX, we need paragraphs — re-extract from file
            paragraphs = None
            if contract.file_type == "docx":
                try:
                    raw_bytes = await storage_client.download_file(
                        bucket=settings.minio_bucket_uploads,
                        key=contract.storage_path,
                    )
                    extracted = ingestion_service.extract_text(raw_bytes, "docx")
                    paragraphs = extracted.get("paragraphs")
                    text = extracted["text"]
                except Exception:
                    # Try local fallback
                    import pathlib
                    local_paths = list(pathlib.Path("data/uploads").rglob(contract.filename))
                    if local_paths:
                        raw_bytes = local_paths[0].read_bytes()
                        extracted = ingestion_service.extract_text(raw_bytes, "docx")
                        paragraphs = extracted.get("paragraphs")
                        text = extracted["text"]
                    else:
                        print("  Could not re-extract DOCX — using stored text with heading-only segmentation")

            segments = segmentation_service.segment(text, paragraphs=paragraphs)
            print(f"  New clause count: {len(segments)}")

            # Create new clause records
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

            await session.flush()

            # Re-embed
            try:
                await embedding_service.embed_and_store_clauses(
                    clauses=clause_records,
                    contract_id=str(contract.id),
                    contract_filename=contract.filename,
                )
                print(f"  Embedded {len(clause_records)} clauses into Qdrant")
            except Exception as e:
                print(f"  Embedding failed: {e}")

        await session.commit()
        print(f"\n{'='*60}")
        print("Done! All contracts re-processed.")


if __name__ == "__main__":
    asyncio.run(main())
