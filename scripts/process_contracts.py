#!/usr/bin/env python3
"""Standalone contract processing script.

Reads PDF/DOCX files from sample_contracts/files/,
runs text extraction (ingestion) and clause segmentation,
and outputs results as JSON + console summary.

Bypasses MinIO, PostgreSQL, Qdrant — uses services directly.
"""

import json
import os
import sys
import time
from pathlib import Path

# Add backend to path so we can import app modules
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

# Set minimal env vars so Settings can load without .env
os.environ.setdefault("SECRET_KEY", "dev-secret")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///dev.db")
os.environ.setdefault("OCR_ENABLED", "false")  # Skip OCR — no tesseract needed

from app.services.ingestion import ingestion_service  # noqa: E402
from app.services.segmentation import segmentation_service  # noqa: E402

FILES_DIR = PROJECT_ROOT / "sample_contracts" / "files"
OUTPUT_DIR = PROJECT_ROOT / "sample_contracts" / "results"


def process_file(filepath: Path) -> dict:
    """Process a single contract file through extraction + segmentation."""
    file_type = filepath.suffix.lstrip(".").lower()
    if file_type not in ("pdf", "docx"):
        return {"error": f"Unsupported file type: {file_type}"}

    raw_bytes = filepath.read_bytes()
    file_size = len(raw_bytes)

    # ── Step 1: Extract text ──────────────────────────────────────
    t0 = time.perf_counter()
    extracted = ingestion_service.extract_text(raw_bytes, file_type)
    extraction_time = time.perf_counter() - t0

    text = extracted["text"]
    page_count = extracted.get("page_count")
    pages = extracted.get("pages")
    paragraphs = extracted.get("paragraphs")

    # ── Step 2: Segment into clauses ──────────────────────────────
    t1 = time.perf_counter()
    segments = segmentation_service.segment(
        text,
        pages=pages,
        paragraphs=paragraphs,
    )
    segmentation_time = time.perf_counter() - t1

    # ── Collect clause details ────────────────────────────────────
    clause_details = []
    for i, seg in enumerate(segments):
        clause_details.append({
            "index": i,
            "clause_type": seg.clause_type,
            "clause_label": seg.clause_label,
            "section_number": seg.section_number,
            "page_number": seg.page_number,
            "text_length": len(seg.text),
            "text_preview": seg.text[:200] + "..." if len(seg.text) > 200 else seg.text,
            "start_char": seg.start_char,
            "end_char": seg.end_char,
            "heading_confidence": seg.heading_confidence,
            "classification_confidence": seg.classification_confidence,
        })

    # ── Clause type distribution ──────────────────────────────────
    type_counts: dict[str, int] = {}
    for seg in segments:
        type_counts[seg.clause_type] = type_counts.get(seg.clause_type, 0) + 1

    return {
        "filename": filepath.name,
        "file_type": file_type,
        "file_size_bytes": file_size,
        "page_count": page_count,
        "extracted_text_length": len(text),
        "extraction_time_s": round(extraction_time, 3),
        "segmentation_time_s": round(segmentation_time, 3),
        "total_time_s": round(extraction_time + segmentation_time, 3),
        "clause_count": len(segments),
        "clause_type_distribution": type_counts,
        "clauses": clause_details,
    }


def main():
    """Process all contract files and output results."""
    if not FILES_DIR.exists():
        print(f"ERROR: Files directory not found: {FILES_DIR}")
        sys.exit(1)

    files = sorted(FILES_DIR.iterdir())
    contract_files = [f for f in files if f.suffix.lower() in (".pdf", ".docx")]

    if not contract_files:
        print("No PDF/DOCX files found.")
        sys.exit(1)

    print(f"\n{'='*80}")
    print(f"  LEGAL RAG — Contract Processing Pipeline")
    print(f"  Processing {len(contract_files)} files from: {FILES_DIR}")
    print(f"{'='*80}\n")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    all_results = []
    total_clauses = 0
    total_pages = 0
    total_chars = 0
    errors = []

    for i, filepath in enumerate(contract_files, 1):
        print(f"[{i:2d}/{len(contract_files)}] {filepath.name}  ", end="", flush=True)
        try:
            t_start = time.perf_counter()
            result = process_file(filepath)
            elapsed = time.perf_counter() - t_start

            n_clauses = result["clause_count"]
            total_clauses += n_clauses
            if result.get("page_count"):
                total_pages += result["page_count"]
            total_chars += result["extracted_text_length"]

            # Type distribution summary
            types = result["clause_type_distribution"]
            typed = sum(v for k, v in types.items() if k != "unknown")
            unknown = types.get("unknown", 0)

            print(
                f"✓  {n_clauses:3d} clauses  "
                f"({typed} typed, {unknown} unknown)  "
                f"{result['extracted_text_length']:,} chars  "
                f"{elapsed:.2f}s"
            )

            all_results.append(result)

        except Exception as exc:
            print(f"✗  ERROR: {exc}")
            errors.append({"filename": filepath.name, "error": str(exc)})
            all_results.append({
                "filename": filepath.name,
                "error": str(exc),
            })

    # ── Save detailed JSON results ────────────────────────────────
    output_file = OUTPUT_DIR / "processing_results.json"
    with open(output_file, "w") as f:
        json.dump(all_results, f, indent=2, default=str)

    # ── Print summary ─────────────────────────────────────────────
    successful = [r for r in all_results if "error" not in r]

    print(f"\n{'='*80}")
    print(f"  PROCESSING SUMMARY")
    print(f"{'='*80}")
    print(f"  Files processed:     {len(contract_files)}")
    print(f"  Successful:          {len(successful)}")
    print(f"  Errors:              {len(errors)}")
    print(f"  Total clauses:       {total_clauses}")
    print(f"  Total pages:         {total_pages}")
    print(f"  Total text chars:    {total_chars:,}")

    if successful:
        avg_clauses = total_clauses / len(successful)
        avg_time = sum(r["total_time_s"] for r in successful) / len(successful)
        print(f"  Avg clauses/file:    {avg_clauses:.1f}")
        print(f"  Avg time/file:       {avg_time:.3f}s")

    # ── Clause type distribution across all files ─────────────────
    overall_types: dict[str, int] = {}
    for r in successful:
        for ctype, count in r["clause_type_distribution"].items():
            overall_types[ctype] = overall_types.get(ctype, 0) + count

    if overall_types:
        print(f"\n  Clause Type Distribution (all files):")
        for ctype, count in sorted(overall_types.items(), key=lambda x: -x[1]):
            pct = count / total_clauses * 100 if total_clauses else 0
            bar = "█" * int(pct / 2)
            print(f"    {ctype:<25s} {count:4d}  ({pct:5.1f}%)  {bar}")

    if errors:
        print(f"\n  Errors:")
        for err in errors:
            print(f"    {err['filename']}: {err['error']}")

    print(f"\n  Detailed results saved to: {output_file}")
    print(f"{'='*80}\n")


if __name__ == "__main__":
    main()
