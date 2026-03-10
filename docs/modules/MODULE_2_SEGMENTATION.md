# Module 2: Clause Segmentation & Legal-Aware Chunking

## Purpose

Split contracts into semantically coherent clauses/sections suitable for embedding and retrieval. Maintain hierarchical structure (contract → section → clause).

## File

`backend/app/services/segmentation.py`

## Input

Normalized text from Module 1 (ingestion).

## Output

```python
ClauseRecord:
    clause_id: UUID
    contract_id: UUID (FK)
    parent_clause_id: UUID | None    # For sub-clauses
    section_title: str
    section_number: str              # e.g., "4.2"
    position_index: int              # Ordering within contract
    text: str
    token_count: int
    clause_type: str | None          # Classified label
    metadata: dict
```

## Chunking Strategy (Recursive, Rule-Based)

### Level 1 — Section Detection

Multiple regex patterns scored with confidence:

```
Pattern: r"^\s*(?:ARTICLE|SECTION|CLAUSE|PART)\s+(?:\d+|[IVXLC]+)[.\s:]"
Pattern: r"^\s*\d+\.\s+[A-Z][A-Z\s]{3,}"
Pattern: r"^\s*(?:[a-z]\)|[ivx]+\)|\(\d+\))"
```

Heuristic signals (each adds to confidence score):
- All-caps line: +0.3
- Followed by paragraph text: +0.2
- Length < 100 chars: +0.2
- Preceded by blank line: +0.1
- Matches known heading keywords: +0.2

**Confidence threshold: 0.7** — below this, don't split. Reduces false positives like "EXHIBIT A" appearing mid-paragraph.

### Level 2 — Clause Splitting

Within detected sections:
- Split on numbered sub-clauses: `(a)`, `(i)`, `1.1`, `1.1.1`
- Definition sections: each defined term = separate chunk
- Schedules/exhibits: treated as separate sections
- If no markers found, split on sentence boundaries (spaCy sentencizer)

### Level 3 — Long Clause Handling

- If chunk > 512 tokens: split at sentence boundaries
- Target: 256–512 tokens per chunk
- **50-token overlap** between splits for cross-boundary context
- Never split mid-sentence

### Post-Segmentation Validation

Reject or fix bad chunks:

| Issue | Action |
|---|---|
| < 20 tokens | Merge with adjacent chunk |
| All-caps only | Likely header fragment → merge with next chunk |
| No verbs (spaCy POS check) | Likely table row leak → flag for review |
| > 512 tokens after splitting | Re-split at sentence level |

All validation failures are logged for debugging.

## Clause Type Classification

Rule-based keyword density matching. Keywords loaded from `config/risk_keywords.yaml` (configurable without code changes):

| Type | Keywords |
|---|---|
| termination | terminat, expir, cancel |
| indemnification | indemnif, hold harmless, defend |
| confidentiality | confidential, non-disclosure, proprietary |
| limitation_of_liability | limitation of liability, aggregate liability, cap |
| non_compete | non-compete, non-solicitation, restrictive covenant |
| governing_law | governing law, jurisdiction, venue |
| force_majeure | force majeure, act of god, unforeseeable |
| payment | payment, invoice, fee, compensation |
| intellectual_property | intellectual property, IP, patent, copyright |
| warranty | warrant, represent, guarantee |

Classification is based on keyword density. Stored as `clause_type` for downstream filtering.

## Token Counting

Uses `tiktoken` (fast, accurate for transformer models). Token count stored per clause for budget management in retrieval and LLM prompts.

## Configuration

| Setting | Default | Description |
|---|---|---|
| `CHUNK_TARGET_TOKENS` | 400 | Ideal chunk size |
| `CHUNK_MAX_TOKENS` | 512 | Hard max before splitting |
| `CHUNK_MIN_TOKENS` | 20 | Merge threshold |
| `CHUNK_OVERLAP_TOKENS` | 50 | Overlap between split chunks |
| `HEADING_CONFIDENCE_THRESHOLD` | 0.7 | Min score for heading detection |
