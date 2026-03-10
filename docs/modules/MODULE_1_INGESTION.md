# Module 1: Data Ingestion & Normalization

## Purpose

Ingest raw contracts (PDF, DOCX) and produce structured, clean text suitable for clause-level processing. Extract metadata and store raw files for audit/reprocessing.

## Responsibilities

1. Accept file uploads via API (`.pdf`, `.docx`)
2. Validate files (magic bytes, MIME type, size limit)
3. Extract text preserving section/clause structure
4. Handle scanned PDFs via OCR fallback
5. Normalize text (whitespace, headers/footers, page numbers)
6. Extract metadata (contract_type, jurisdiction, dates, parties)
7. Deduplicate by content hash
8. Store raw file to MinIO, metadata to PostgreSQL

## File

`backend/app/services/ingestion.py`

## Input

- Uploaded file: `.pdf` or `.docx` (max 50MB)
- Optional metadata overrides from user

## Output

```python
ContractRecord:
    contract_id: UUID
    filename: str
    content_hash: str        # SHA-256 for dedup
    metadata: ContractMetadata
    raw_text: str
    page_count: int
    ingestion_version: str   # e.g., "0.1.0"
    status: UPLOADED → PROCESSING
    created_at: datetime
```

## Processing Pipeline

### 1. File Validation

- Check MIME type AND magic bytes (`python-magic`) — catches renamed files
- Enforce max size (configurable, default 50MB)
- Reject encrypted/password-protected PDFs with clear error

### 2. Text Extraction

| Source | Primary | Fallback | Last Resort |
|---|---|---|---|
| PDF (digital) | pdfplumber | PyMuPDF | — |
| PDF (scanned) | pdfplumber → detects low text | — | pytesseract + pdf2image |
| DOCX | python-docx | — | — |

**Page-by-page streaming**: Process one page at a time via context manager. Prevents OOM on 500+ page contracts.

**Parallel OCR**: When OCR triggers, process pages in parallel using `ThreadPoolExecutor(max_workers=4)`. 100-page scanned PDF: ~1min instead of ~5min.

**OCR trigger**: If extracted text < 100 chars/page, assume scanned and fall back to OCR.

### 3. Text Normalization

Applied after extraction, before storage:

- Unicode NFC normalization
- Remove repeating headers/footers (detected across pages)
- Collapse whitespace (preserve newlines)
- Remove page numbers on isolated lines
- Strip control characters

**CRITICAL: Do NOT lowercase. Do NOT strip punctuation.** Legal semantics depend on case and symbols.

### 4. Metadata Extraction

All fields are optional — extraction is best-effort, never blocks ingestion:

| Field | Method |
|---|---|
| contract_type | Keyword classifier on first 500 tokens |
| parties | spaCy NER (ORG/PERSON) on first 2 pages |
| effective_date | Regex + dateutil.parser |
| jurisdiction | Keyword match in governing law section |

### 5. Deduplication

- SHA-256 hash of full normalized text
- If duplicate found → return existing contract_id, skip processing
- Content hash stored in PostgreSQL for future checks

## Async Execution

Runs as a Celery task (`workers/ingestion_tasks.py`):
- API returns `job_id` immediately
- Task processes file, updates contract status in DB
- Frontend polls job status or receives WebSocket updates

## Configuration

| Setting | Default | Description |
|---|---|---|
| `MAX_UPLOAD_SIZE_MB` | 50 | Max file size |
| `OCR_ENABLED` | true | Enable OCR fallback |
| `OCR_WORKERS` | 4 | Parallel OCR threads |
| `OCR_MIN_TEXT_PER_PAGE` | 100 | Chars below which OCR triggers |

## Dependencies

- `pdfplumber`, `PyMuPDF`, `python-docx`
- `pytesseract`, `pdf2image` (OCR)
- `python-magic` (file validation)
- `spacy` with `en_core_web_trf` (NER)
- `python-dateutil` (date parsing)

## Error Handling

| Error | Response |
|---|---|
| Unsupported file type | 400 UnsupportedFileTypeError |
| File too large | 413 FileTooLargeError |
| Corrupted/encrypted file | 400 CorruptedFileError |
| Duplicate contract | 409 DuplicateContractError (returns existing ID) |
| Extraction failure | 500 ExtractionError (logged, contract marked FAILED) |
