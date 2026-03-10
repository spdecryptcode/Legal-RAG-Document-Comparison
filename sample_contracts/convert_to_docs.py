"""
Convert CUAD contract texts to PDF and DOCX sample files.
Picks a diverse set of contract types for testing the Legal RAG ingestion pipeline.
"""

import json
import os
import re
import textwrap
from pathlib import Path

from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.units import inch

CUAD_JSON = Path(__file__).parent / "CUADv1.json"
OUTPUT_DIR = Path(__file__).parent / "files"

# Pick 10 diverse contracts from different types
TARGET_INDICES = {
    0:   "Distributor Agreement",
    12:  "Agency Agreement",
    25:  "Collaboration Agreement",
    50:  "Consulting Agreement",
    80:  "Development Agreement",
    120: "Franchise Agreement",
    160: "Hosting Agreement",
    200: "License Agreement",
    300: "Service Agreement",
    400: "Supply Agreement",
}


def sanitize_filename(title: str) -> str:
    """Convert a CUAD title to a safe, readable filename."""
    # Remove company prefixes like "COMPANYNAME_date-EX-10-"
    name = re.sub(r"^[A-Z0-9_]+\d{2}_\d{2}_\d{4}-EX-\d+-", "", title)
    name = re.sub(r"^[A-Z0-9_]+-EX-\d+[\.\d]*-", "", name)
    # Clean up
    name = name.strip().replace(" ", "_")
    name = re.sub(r"[^a-zA-Z0-9_\-]", "", name)
    return name[:80] if name else "contract"


def create_pdf(text: str, output_path: Path, title: str) -> None:
    """Generate a multi-page PDF from contract text."""
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
        leftMargin=1 * inch,
        rightMargin=1 * inch,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ContractTitle",
        parent=styles["Heading1"],
        fontSize=14,
        spaceAfter=20,
        alignment=1,  # center
    )
    body_style = ParagraphStyle(
        "ContractBody",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        spaceAfter=6,
    )
    heading_style = ParagraphStyle(
        "ContractHeading",
        parent=styles["Heading2"],
        fontSize=12,
        spaceBefore=12,
        spaceAfter=6,
    )

    story = []
    story.append(Paragraph(title.replace("&", "&amp;"), title_style))
    story.append(Spacer(1, 0.3 * inch))

    # Split into paragraphs and render
    paragraphs = text.split("\n")
    for para in paragraphs:
        para = para.strip()
        if not para:
            story.append(Spacer(1, 6))
            continue

        # Escape XML characters
        safe = para.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

        # Detect headings (all caps lines, numbered sections)
        if (
            para.isupper() and len(para) < 100
            or re.match(r"^\d+\.\s+[A-Z]", para)
            or re.match(r"^(ARTICLE|SECTION|EXHIBIT)\s", para, re.I)
        ):
            story.append(Paragraph(safe, heading_style))
        else:
            story.append(Paragraph(safe, body_style))

    doc.build(story)


def create_docx(text: str, output_path: Path, title: str) -> None:
    """Generate a DOCX file from contract text."""
    doc = Document()

    # Set default font
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Calibri"
    font.size = Pt(11)

    # Title
    heading = doc.add_heading(title, level=0)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Split into paragraphs
    paragraphs = text.split("\n")
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        # Detect headings
        if (
            para.isupper() and len(para) < 100
            or re.match(r"^\d+\.\s+[A-Z]", para)
            or re.match(r"^(ARTICLE|SECTION|EXHIBIT)\s", para, re.I)
        ):
            doc.add_heading(para, level=2)
        else:
            doc.add_paragraph(para)

    doc.save(str(output_path))


def main():
    print(f"Loading CUAD data from {CUAD_JSON} ...")
    with open(CUAD_JSON) as f:
        data = json.load(f)

    contracts = data["data"]
    print(f"Found {len(contracts)} contracts")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    created = []
    for idx, desc in TARGET_INDICES.items():
        if idx >= len(contracts):
            continue

        entry = contracts[idx]
        title = entry["title"]
        text = entry["paragraphs"][0]["context"]
        base_name = sanitize_filename(title)

        # Create both PDF and DOCX for each
        pdf_path = OUTPUT_DIR / f"{base_name}.pdf"
        docx_path = OUTPUT_DIR / f"{base_name}.docx"

        print(f"\n[{idx}] {title}")
        print(f"  Text length: {len(text):,} chars")

        try:
            create_pdf(text, pdf_path, title)
            print(f"  PDF: {pdf_path.name} ({pdf_path.stat().st_size:,} bytes)")
            created.append(pdf_path.name)
        except Exception as e:
            print(f"  PDF failed: {e}")

        try:
            create_docx(text, docx_path, title)
            print(f"  DOCX: {docx_path.name} ({docx_path.stat().st_size:,} bytes)")
            created.append(docx_path.name)
        except Exception as e:
            print(f"  DOCX failed: {e}")

    print(f"\n{'='*60}")
    print(f"Created {len(created)} files in {OUTPUT_DIR}/")
    for name in sorted(created):
        print(f"  {name}")


if __name__ == "__main__":
    main()
