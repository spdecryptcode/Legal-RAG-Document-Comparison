"""
Text normalization utilities for legal documents.
Applied before embedding and comparison — NOT for display.
CRITICAL: Do NOT lowercase or strip punctuation — legal semantics depend on case and symbols.
"""

from __future__ import annotations

import re
import unicodedata


def normalize_text(text: str) -> str:
    """
    Normalize text for embedding and comparison.
    - Unicode NFC normalization
    - Collapse whitespace
    - Strip control characters (keep newlines)
    - Remove page numbers on isolated lines
    - Do NOT lowercase or remove punctuation.
    """
    # Unicode NFC normalization
    text = unicodedata.normalize("NFC", text)

    # Strip control characters (except newlines and tabs)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", text)

    # Remove page numbers on isolated lines (e.g., "  -3-  " or "  12  ")
    text = re.sub(r"^\s*-?\s*\d{1,4}\s*-?\s*$", "", text, flags=re.MULTILINE)

    # Collapse multiple blank lines into one
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Collapse multiple spaces/tabs into single space (preserve newlines)
    text = re.sub(r"[^\S\n]+", " ", text)

    # Strip leading/trailing whitespace per line
    text = "\n".join(line.strip() for line in text.splitlines())

    # Strip leading/trailing whitespace overall
    text = text.strip()

    return text


def remove_headers_footers(pages: list[str], threshold: float = 0.6) -> list[str]:
    """
    Detect and remove repeating headers/footers across pages.
    A line is considered a header/footer if it appears in > threshold fraction of pages.
    """
    if len(pages) < 3:
        return pages

    # Collect first and last 3 lines of each page
    first_lines: dict[str, int] = {}
    last_lines: dict[str, int] = {}

    for page in pages:
        lines = [l.strip() for l in page.strip().splitlines() if l.strip()]
        for line in lines[:3]:
            normalized = re.sub(r"\d+", "#", line.lower().strip())
            if len(normalized) > 5:
                first_lines[normalized] = first_lines.get(normalized, 0) + 1
        for line in lines[-3:]:
            normalized = re.sub(r"\d+", "#", line.lower().strip())
            if len(normalized) > 5:
                last_lines[normalized] = last_lines.get(normalized, 0) + 1

    n_pages = len(pages)
    min_count = int(n_pages * threshold)

    header_patterns = {p for p, c in first_lines.items() if c >= min_count}
    footer_patterns = {p for p, c in last_lines.items() if c >= min_count}

    cleaned_pages: list[str] = []
    for page in pages:
        lines = page.splitlines()
        cleaned_lines: list[str] = []
        for line in lines:
            normalized = re.sub(r"\d+", "#", line.lower().strip())
            if normalized in header_patterns or normalized in footer_patterns:
                continue
            cleaned_lines.append(line)
        cleaned_pages.append("\n".join(cleaned_lines))

    return cleaned_pages


def prepare_for_embedding(text: str, instruction: str = "") -> str:
    """
    Prepare text specifically for embedding.
    Adds instruction prefix for instruction-tuned models (e.g., BGE).
    Does NOT lowercase or strip punctuation.
    """
    normalized = normalize_text(text)
    if instruction:
        return f"{instruction}{normalized}"
    return normalized
