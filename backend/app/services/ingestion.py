"""Module 1: Document Ingestion Service.

Handles PDF and DOCX text extraction with OCR fallback.
Implements page-by-page streaming for memory efficiency.
"""

import io
import re

import pdfplumber
import pytesseract
import structlog
from docx import Document as DocxDocument
from PIL import Image

from app.config import settings
from app.utils.text import normalize_text, remove_headers_footers

logger = structlog.get_logger(__name__)


class IngestionService:
    """Extract text from PDF and DOCX files."""

    def extract_text(self, content: bytes, file_type: str) -> dict:
        """Extract text from a document.

        Args:
            content: Raw file bytes.
            file_type: 'pdf' or 'docx'.

        Returns:
            dict with keys: text, page_count, metadata, pages
        """
        if file_type == "pdf":
            return self._extract_pdf(content)
        elif file_type == "docx":
            return self._extract_docx(content)
        else:
            raise ValueError(f"Unsupported file type: {file_type}")

    def _extract_pdf(self, content: bytes) -> dict:
        """Extract text from PDF page by page with OCR fallback."""
        pages = []
        full_text_parts = []
        metadata = {}

        with pdfplumber.open(io.BytesIO(content)) as pdf:
            metadata = {
                "page_count": len(pdf.pages),
                "pdf_metadata": pdf.metadata or {},
            }

            for page_num, page in enumerate(pdf.pages, 1):
                page_text = page.extract_text() or ""

                # OCR fallback if text extraction yields little content
                if (
                    settings.ocr_enabled
                    and len(page_text.strip()) < 50
                ):
                    page_text = self._ocr_page(page, page_num)

                # Clean the page text
                page_text = normalize_text(page_text)
                full_text_parts.append(page_text)

                if page_num % 10 == 0:
                    logger.debug(
                        "pdf_progress",
                        page=page_num,
                        total=len(pdf.pages),
                    )

        # Remove repeating headers/footers across all pages
        cleaned_pages = remove_headers_footers(full_text_parts)

        for page_num, page_text in enumerate(cleaned_pages, 1):
            pages.append({"page_number": page_num, "text": page_text})

        full_text = "\n\n".join(cleaned_pages)

        return {
            "text": full_text,
            "page_count": len(pages),
            "metadata": metadata,
            "pages": pages,
        }

    def _ocr_page(self, page, page_num: int) -> str:
        """OCR a PDF page using Tesseract."""
        try:
            # Convert page to image
            img = page.to_image(resolution=settings.ocr_dpi)
            pil_image = img.original

            # Run OCR
            text = pytesseract.image_to_string(
                pil_image,
                lang=settings.ocr_language,
                config="--oem 3 --psm 6",
            )
            logger.debug("ocr_applied", page=page_num, chars=len(text))
            return text
        except Exception as e:
            logger.warning("ocr_failed", page=page_num, error=str(e))
            return ""

    def _extract_docx(self, content: bytes) -> dict:
        """Extract text from DOCX document."""
        doc = DocxDocument(io.BytesIO(content))

        paragraphs = []
        full_text_parts = []

        for i, para in enumerate(doc.paragraphs):
            text = para.text.strip()
            if text:
                text = normalize_text(text)
                paragraphs.append(
                    {
                        "index": i,
                        "text": text,
                        "style": para.style.name if para.style else None,
                        "is_heading": (
                            para.style and "heading" in para.style.name.lower()
                        )
                        if para.style
                        else False,
                    }
                )
                full_text_parts.append(text)

        # Also extract from tables
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(
                    cell.text.strip() for cell in row.cells if cell.text.strip()
                )
                if row_text:
                    full_text_parts.append(normalize_text(row_text))

        full_text = "\n\n".join(full_text_parts)

        metadata = {
            "page_count": None,  # DOCX doesn't have reliable page count
            "paragraph_count": len(paragraphs),
            "table_count": len(doc.tables),
            "core_properties": {
                "author": doc.core_properties.author,
                "title": doc.core_properties.title,
                "created": (
                    doc.core_properties.created.isoformat()
                    if doc.core_properties.created
                    else None
                ),
            },
        }

        return {
            "text": full_text,
            "page_count": None,
            "metadata": metadata,
            "pages": None,  # DOCX doesn't have page-level text
            "paragraphs": paragraphs,
        }


# Singleton
ingestion_service = IngestionService()
