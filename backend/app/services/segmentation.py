"""Module 2: Document Segmentation Service.

Segments extracted text into individual clauses using heading detection,
section numbering, and NLP-based sentence boundary detection.
Assigns clause types via keyword classification with confidence scores.
"""

import re
from dataclasses import dataclass, field

import structlog

from app.schemas.common import ClauseType

logger = structlog.get_logger(__name__)

# ── Heading patterns ─────────────────────────────────────────────────────

# Patterns that indicate a section heading
HEADING_PATTERNS = [
    # Numbered sections: "1.", "1.1", "1.1.1", "Section 1"
    re.compile(
        r"^(?:section\s+)?(\d+(?:\.\d+)*)\s*[.:\-–—]\s*(.+)",
        re.IGNORECASE,
    ),
    # Article headers: "ARTICLE I", "Article 1"
    re.compile(
        r"^article\s+([IVXLCDM\d]+)\s*[.:\-–—]?\s*(.*)",
        re.IGNORECASE,
    ),
    # Lettered sections: "(a)", "(b)", "(i)", "(ii)"
    re.compile(
        r"^\(([a-z]|[ivxlcdm]+)\)\s+(.+)",
        re.IGNORECASE,
    ),
    # All-caps headings (at least 3 words)
    re.compile(r"^([A-Z][A-Z\s]{8,})$"),
]

# ── Clause type classification keywords ──────────────────────────────────

CLAUSE_TYPE_KEYWORDS: dict[str, list[str]] = {
    ClauseType.INDEMNIFICATION.value: [
        "indemnif", "hold harmless", "defend and indemnify",
        "indemnification", "indemnity",
    ],
    ClauseType.LIMITATION_OF_LIABILITY.value: [
        "limitation of liability", "limit of liability",
        "aggregate liability", "cap on liability",
        "in no event shall", "shall not exceed",
    ],
    ClauseType.TERMINATION.value: [
        "termination", "terminate", "expiration",
        "term and termination", "right to terminate",
    ],
    ClauseType.CONFIDENTIALITY.value: [
        "confidential", "non-disclosure", "nda",
        "proprietary information", "trade secret",
    ],
    ClauseType.INTELLECTUAL_PROPERTY.value: [
        "intellectual property", "patent", "copyright",
        "trademark", "trade mark", "ip rights",
        "license grant", "work product",
    ],
    ClauseType.NON_COMPETE.value: [
        "non-compete", "noncompete", "non-competition",
        "non-solicitation", "restrictive covenant",
    ],
    ClauseType.PAYMENT_TERMS.value: [
        "payment", "compensation", "fees", "invoic",
        "net 30", "net 60", "billing",
    ],
    ClauseType.WARRANTY.value: [
        "warrant", "representation", "as is",
        "disclaimer", "merchantability", "fitness",
    ],
    ClauseType.FORCE_MAJEURE.value: [
        "force majeure", "act of god", "unforeseeable",
        "beyond reasonable control", "pandemic",
    ],
    ClauseType.GOVERNING_LAW.value: [
        "governing law", "jurisdiction", "applicable law",
        "venue", "arbitration", "dispute resolution",
    ],
    ClauseType.ASSIGNMENT.value: [
        "assignment", "assignable", "transfer of rights",
        "successors and assigns",
    ],
    ClauseType.DATA_PROTECTION.value: [
        "data protection", "privacy", "personal data",
        "gdpr", "data processing", "data controller",
    ],
    ClauseType.GENERAL.value: [
        "entire agreement", "severability", "waiver",
        "amendment", "notice", "miscellaneous",
    ],
}


@dataclass
class SegmentedClause:
    """A single segmented clause."""

    clause_type: str
    clause_label: str
    text: str
    section_number: str | None = None
    page_number: int | None = None
    start_char: int = 0
    end_char: int = 0
    heading_confidence: float = 0.0
    classification_confidence: float = 0.0


class SegmentationService:
    """Segment contract text into individual clauses."""

    # ── Inline heading patterns ────────────────────────────────────────
    # Used to inject line breaks before heading-like patterns that appear
    # mid-paragraph (common in DOCX where entire sections are one paragraph).
    _INLINE_HEADING_RE = re.compile(
        r"(?<=[.!?;]\s)"                # preceded by end-of-sentence punctuation
        r"("
        r"(?:Section\s+)?\d+(?:\.\d+)*\s*[.:\-–—]\s"  # numbered: 1., 1.1, Section 2:
        r"|ARTICLE\s+[IVXLCDM\d]+"                      # ARTICLE I, ARTICLE II
        r"|\([a-z]\)\s"                                  # lettered: (a), (b)
        r"|\([ivx]+\)\s"                                 # roman lettered: (i), (ii)
        r")",
        re.IGNORECASE,
    )

    def _normalize_text_for_segmentation(self, text: str) -> str:
        """Inject line breaks before heading patterns embedded mid-paragraph.

        DOCX text often has entire sections in one paragraph, e.g.:
          "...this Agreement. 2.1 R&D Work Plan. The Parties agree..."
        This method inserts ``\\n`` before "2.1 R&D Work Plan" so that
        ``_segment_by_headings`` can detect it as a new clause boundary.
        """
        return self._INLINE_HEADING_RE.sub(r"\n\1", text)

    def segment(
        self,
        text: str,
        pages: list[dict] | None = None,
        paragraphs: list[dict] | None = None,
    ) -> list[SegmentedClause]:
        """Segment document text into clauses.

        Both PDF and DOCX now use the same heading-regex segmentation on the
        full extracted text.  For DOCX, paragraph-style hints inject extra
        newlines before styled headings, and an inline-heading normaliser
        breaks apart dense paragraphs so that the regex segmenter can detect
        section boundaries.  This guarantees consistent clause granularity
        regardless of file format.
        """
        if paragraphs:
            # Rebuild text with explicit newlines before styled headings so
            # the regex-based segmenter can detect them as section breaks.
            rebuilt_parts: list[str] = []
            for para in paragraphs:
                if para.get("is_heading") and rebuilt_parts:
                    rebuilt_parts.append("\n")  # extra break before heading
                rebuilt_parts.append(para["text"])
            text_for_segmentation = "\n".join(rebuilt_parts)
        else:
            text_for_segmentation = text

        # Normalise: inject line breaks before inline heading patterns found
        # mid-paragraph (critical for DOCX where sections run together).
        text_for_segmentation = self._normalize_text_for_segmentation(
            text_for_segmentation
        )

        clauses = self._segment_by_headings(text_for_segmentation)

        # Sub-segment any oversized clauses that the first pass didn't break.
        clauses = self._subsegment_large_clauses(clauses)

        # Assign page numbers if available
        if pages and clauses:
            self._assign_page_numbers(clauses, pages)

        # Classify each clause
        for clause in clauses:
            clause_type, confidence = self._classify_clause(
                clause.clause_label, clause.text
            )
            clause.clause_type = clause_type
            clause.classification_confidence = confidence

        logger.info("segmentation_complete", clause_count=len(clauses))
        return clauses

    def _segment_by_headings(self, text: str) -> list[SegmentedClause]:
        """Segment text by detecting headings."""
        lines = text.split("\n")
        clauses: list[SegmentedClause] = []
        current_heading = ""
        current_section = None
        current_text_lines: list[str] = []
        current_start = 0
        heading_confidence = 0.0

        char_offset = 0

        for line in lines:
            stripped = line.strip()

            # Check if this line is a heading
            is_heading, section_num, heading_text, confidence = self._detect_heading(
                stripped
            )

            if is_heading and current_text_lines:
                # Save previous clause
                clause_text = "\n".join(current_text_lines).strip()
                if clause_text and len(clause_text) > 20:
                    clauses.append(
                        SegmentedClause(
                            clause_type=ClauseType.UNKNOWN.value,
                            clause_label=current_heading or "Untitled Section",
                            text=clause_text,
                            section_number=current_section,
                            start_char=current_start,
                            end_char=char_offset,
                            heading_confidence=heading_confidence,
                        )
                    )

                # Start new clause
                current_heading = heading_text or stripped
                current_section = section_num
                current_text_lines = [stripped]
                current_start = char_offset
                heading_confidence = confidence
            else:
                current_text_lines.append(stripped)

            char_offset += len(line) + 1  # +1 for \n

        # Save last clause
        if current_text_lines:
            clause_text = "\n".join(current_text_lines).strip()
            if clause_text and len(clause_text) > 20:
                clauses.append(
                    SegmentedClause(
                        clause_type=ClauseType.UNKNOWN.value,
                        clause_label=current_heading or "Final Section",
                        text=clause_text,
                        section_number=current_section,
                        start_char=current_start,
                        end_char=char_offset,
                        heading_confidence=heading_confidence,
                    )
                )

        return clauses

    def _segment_docx(
        self, paragraphs: list[dict]
    ) -> list[SegmentedClause]:
        """Segment DOCX using paragraph style information."""
        clauses: list[SegmentedClause] = []
        current_heading = ""
        current_text_parts: list[str] = []
        current_start = 0
        char_offset = 0

        for para in paragraphs:
            text = para["text"]
            is_heading = para.get("is_heading", False)

            if is_heading and current_text_parts:
                clause_text = "\n".join(current_text_parts).strip()
                if clause_text and len(clause_text) > 20:
                    clauses.append(
                        SegmentedClause(
                            clause_type=ClauseType.UNKNOWN.value,
                            clause_label=current_heading or "Untitled",
                            text=clause_text,
                            start_char=current_start,
                            end_char=char_offset,
                            heading_confidence=0.9,  # Style-based = high confidence
                        )
                    )
                current_heading = text
                current_text_parts = [text]
                current_start = char_offset
            else:
                if is_heading:
                    current_heading = text
                current_text_parts.append(text)

            char_offset += len(text) + 2  # +2 for paragraph break

        # Save last
        if current_text_parts:
            clause_text = "\n".join(current_text_parts).strip()
            if clause_text and len(clause_text) > 20:
                clauses.append(
                    SegmentedClause(
                        clause_type=ClauseType.UNKNOWN.value,
                        clause_label=current_heading or "Final Section",
                        text=clause_text,
                        start_char=current_start,
                        end_char=char_offset,
                        heading_confidence=0.9,
                    )
                )

        return clauses

    # ── Minimum clause text length to trigger sub-segmentation ───
    _SUBSEGMENT_THRESHOLD = 800  # characters

    def _subsegment_large_clauses(
        self, clauses: list[SegmentedClause]
    ) -> list[SegmentedClause]:
        """Re-segment oversized clauses using regex heading detection.

        Any clause longer than ``_SUBSEGMENT_THRESHOLD`` characters is run
        through ``_segment_by_headings`` so that numbered sub-sections
        (1.1, 1.2, (a), (b), ALL-CAPS headings, etc.) get split into
        individual clauses.  This ensures DOCX style-based segmentation
        reaches the same granularity as PDF regex-based segmentation.
        """
        result: list[SegmentedClause] = []
        split_count = 0

        for clause in clauses:
            if len(clause.text) <= self._SUBSEGMENT_THRESHOLD:
                result.append(clause)
                continue

            # Run heading-based sub-segmentation on this clause's text
            sub_clauses = self._segment_by_headings(clause.text)

            if len(sub_clauses) <= 1:
                # No further splitting possible — keep original
                result.append(clause)
                continue

            # Adjust char offsets relative to the parent clause
            for sc in sub_clauses:
                sc.start_char += clause.start_char
                sc.end_char += clause.start_char
                sc.page_number = clause.page_number
            result.extend(sub_clauses)
            split_count += 1

        if split_count:
            logger.info(
                "subsegmented_large_clauses",
                original_count=len(clauses),
                new_count=len(result),
                clauses_split=split_count,
            )
        return result

    def _detect_heading(
        self, line: str
    ) -> tuple[bool, str | None, str | None, float]:
        """Detect if a line is a section heading.

        Returns:
            (is_heading, section_number, heading_text, confidence)
        """
        if not line or len(line) > 200:
            return False, None, None, 0.0

        # Check numbered patterns (highest confidence)
        for pattern in HEADING_PATTERNS[:2]:
            match = pattern.match(line)
            if match:
                groups = match.groups()
                section_num = groups[0] if groups else None
                heading_text = groups[1].strip() if len(groups) > 1 else line
                return True, section_num, heading_text or line, 0.95

        # Check lettered patterns
        match = HEADING_PATTERNS[2].match(line)
        if match:
            return True, f"({match.group(1)})", match.group(2).strip(), 0.7

        # All-caps heading
        match = HEADING_PATTERNS[3].match(line)
        if match and len(line) < 100:
            return True, None, line, 0.8

        # Short line ending with colon
        if line.endswith(":") and len(line) < 80 and "\n" not in line:
            return True, None, line.rstrip(":").strip(), 0.6

        return False, None, None, 0.0

    def _classify_clause(
        self, heading: str, text: str
    ) -> tuple[str, float]:
        """Classify a clause type based on heading and content keywords.

        Returns:
            (clause_type, confidence)
        """
        combined = f"{heading} {text}".lower()
        best_type = ClauseType.UNKNOWN.value
        best_score = 0.0

        for clause_type, keywords in CLAUSE_TYPE_KEYWORDS.items():
            score = 0.0
            matches = 0
            for keyword in keywords:
                if keyword in combined:
                    matches += 1
                    # Weighted: heading match > body match
                    if keyword in heading.lower():
                        score += 2.0
                    else:
                        score += 1.0

            if matches > 0:
                # Normalize: max possible = 2 * len(keywords)
                confidence = min(score / (2.0 * len(keywords)) + 0.3, 1.0)
                if confidence > best_score:
                    best_score = confidence
                    best_type = clause_type

        return best_type, round(best_score, 3)

    def _assign_page_numbers(
        self, clauses: list[SegmentedClause], pages: list[dict]
    ) -> None:
        """Assign page numbers to clauses based on character offsets."""
        page_offsets = []
        offset = 0
        for page in pages:
            page_offsets.append((offset, offset + len(page["text"]), page["page_number"]))
            offset += len(page["text"]) + 2

        for clause in clauses:
            for start, end, page_num in page_offsets:
                if clause.start_char >= start and clause.start_char < end:
                    clause.page_number = page_num
                    break


# Singleton
segmentation_service = SegmentationService()
