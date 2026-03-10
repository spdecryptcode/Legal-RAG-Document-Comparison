# System Architecture

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Client Browser                           │
└───────────────────────────┬─────────────────────────────────────┘
                            │ HTTPS
                            ▼
┌─────────────────────────────────────────────────────────────────┐
│  Nginx (Reverse Proxy + TLS)                                    │
│  ├── / → React Static Files                                    │
│  └── /api/* → FastAPI :8000                                    │
└───────────────────────────┬─────────────────────────────────────┘
                            │
              ┌─────────────┴──────────────┐
              ▼                            ▼
┌──────────────────────┐    ┌──────────────────────────┐
│   FastAPI (api)       │    │   Celery Worker           │
│   :8000               │    │   (async tasks)           │
│                       │    │                           │
│   • REST endpoints    │    │   • Ingestion tasks       │
│   • JWT auth          │    │   • Analysis tasks        │
│   • SSE streaming     │    │   • Redline tasks         │
│   • WebSocket         │    │   • Embedding generation  │
│   • Rate limiting     │    │                           │
│   • GZip compression  │    │                           │
│   • Idempotency       │    │                           │
└──────┬───────────────┘    └──────┬────────────────────┘
       │                           │
       └─────────┬─────────────────┘
                 │
    ┌────────────┼────────────┬──────────────┐
    ▼            ▼            ▼              ▼
┌────────┐ ┌─────────┐ ┌──────────┐ ┌────────────┐
│Postgres│ │  Redis   │ │  Qdrant  │ │   MinIO    │
│ :5432  │ │  :6379   │ │  :6333   │ │   :9000    │
│        │ │          │ │          │ │            │
│ • ORM  │ │ • Broker │ │ • Vectors│ │ • Uploads  │
│ • Meta │ │ • Cache  │ │ • HNSW   │ │ • Exports  │
│ • Audit│ │ • Pub/Sub│ │ • Hybrid │ │ • Backups  │
└────────┘ └─────────┘ └──────────┘ └────────────┘
                              │
                              │ Query
                              ▼
                    ┌──────────────────┐
                    │  vLLM / Ollama   │
                    │  :8001           │
                    │                  │
                    │  Llama 3.3-8B    │
                    │  (AWQ quantized) │
                    └──────────────────┘
```

## Data Flow Pipeline

```
[Contract Upload (.pdf/.docx)]
         │
         ▼
[Module 1: Ingestion & Normalization]
  • File validation (magic bytes, MIME, size)
  • Text extraction (pdfplumber → PyMuPDF → OCR fallback)
  • Page-by-page streaming (memory-safe)
  • Parallel OCR for scanned PDFs
  • Header/footer removal
  • Metadata extraction (parties, dates, jurisdiction)
  • Content deduplication (SHA-256)
  • Store raw file → MinIO, metadata → PostgreSQL
         │
         ▼
[Module 2: Clause Segmentation]
  • Confidence-scored heading detection
  • Recursive chunking: section → clause → sentence
  • 256-512 token target, 50-token overlap
  • Post-validation (reject fragments, merge short chunks)
  • Clause type classification (keyword-based)
  • Store clauses → PostgreSQL
         │
         ▼
[Module 3: Clause-Level Embeddings]
  • BGE-large-en-v1.5 (1024-dim, instruction-tuned)
  • ONNX INT8 on CPU (tuned thread pool)
  • Embedding cache (hash-based dedup)
  • Model preloaded at worker startup
  • Batch encode + batch upsert
  • Store vectors → Qdrant, version → PostgreSQL
         │
         ▼
[Module 4: Retrieval]
  • Hybrid search: dense + BM25 sparse (Qdrant native)
  • Reciprocal Rank Fusion
  • Metadata filters (clause_type, jurisdiction, date)
  • MMR re-ranking (numpy matrix ops, pre-filtered)
  • Redis cache (1hr TTL)
  • Graceful degradation if Qdrant down
         │
         ▼
[Module 5: Comparison & Risk Detection]
  • Same-type clause comparison
  • Per-clause-type similarity thresholds (configurable)
  • Sentence-then-token diff (5-10x faster)
  • Novelty detection (no precedent found)
  • Weighted keyword risk flags (YAML config)
  • Store risk assessments → PostgreSQL
         │
         ▼
[Module 6: LLM Redlining]
  • Batch clause processing (3-4 per prompt)
  • Prompt prefix caching (vLLM --enable-prefix-caching)
  • Structured output (guided JSON / response_format)
  • SSE streaming to frontend
  • Post-validation: source refs, semantic diff, confidence
  • Store redline results → PostgreSQL
         │
         ▼
[Structured Output → UI / Export (JSON, CSV, PDF)]
```

## Module Dependency Graph

```
                    ┌─────────────┐
                    │  config.py  │
                    └──────┬──────┘
                           │
              ┌────────────┼────────────────┐
              ▼            ▼                ▼
        ┌──────────┐ ┌──────────┐    ┌──────────┐
        │ logging  │ │exceptions│    │  schemas  │
        └──────────┘ └──────────┘    └──────────┘
                           │                │
    ┌──────────────────────┼────────────────┤
    ▼                      ▼                ▼
┌────────┐          ┌──────────┐     ┌──────────┐
│clients │          │  models  │     │   utils  │
│(qdrant,│          │  (ORM)   │     │(text,hash│
│llm,s3) │          └────┬─────┘     │ diff)    │
└───┬────┘               │          └──────────┘
    │              ┌─────┴──────┐
    │              ▼            ▼
    │        ┌──────────┐ ┌──────────┐
    │        │ db/      │ │repository│
    │        │ session  │ │          │
    │        └──────────┘ └──────────┘
    │              │
    └──────┬───────┘
           ▼
    ┌──────────────┐
    │   services   │
    │ (ingestion,  │
    │  segment,    │
    │  embed,      │
    │  retrieve,   │
    │  compare,    │
    │  redline)    │
    └──────┬───────┘
           │
    ┌──────┴───────┐
    ▼              ▼
┌────────┐  ┌──────────┐
│  API   │  │ Celery   │
│endpoints│  │ workers  │
└────────┘  └──────────┘
```

## Key Design Decisions

### 1. Clause-Level Granularity

All operations (embedding, retrieval, comparison, redlining) operate at the clause level, not document level. This provides:
- **Precise retrieval**: Find the exact matching clause, not a vaguely similar document
- **Granular risk detection**: Flag specific problematic clauses, not entire contracts
- **Focused LLM context**: Smaller, targeted prompts produce better-grounded output

### 2. Hybrid Retrieval (Dense + Sparse)

Pure dense retrieval misses exact legal terminology matches. Pure keyword search misses semantic similarity. Combining both via Reciprocal Rank Fusion captures both:
- Dense: "The agreement may be terminated for cause" matches "Either party can end the contract for breach"
- Sparse: "Section 4.2(a)" matches "Section 4.2(a)" exactly
- Fusion: Both types of relevance are captured

### 3. No Lowercasing, No Punctuation Removal

Legal text has case-sensitive semantics:
- "SHALL" (mandatory obligation) vs "shall" (weaker convention in some jurisdictions)
- "§4.2(a)" (section reference) vs "42a" (meaningless after stripping)
- "MUST NOT" (prohibition) loses emphasis if lowercased

Embedding models (BGE, LegalBERT) are trained on cased text and handle this correctly.

### 4. Configurable Risk Thresholds per Clause Type

A 0.85 similarity threshold makes sense for boilerplate governing law clauses but is too loose for indemnification clauses where small wording differences have major legal implications. Thresholds are per-clause-type in `config/risk_keywords.yaml`.

### 5. Graceful Degradation

If Qdrant goes down, the system doesn't crash:
- Retrieval returns empty with a warning flag
- Comparison uses keyword-only risk detection
- LLM redlining returns "insufficient precedent" instead of hallucinating
- All degraded states are logged and alerted

### 6. Grounded LLM Output with Post-Validation

Every LLM suggestion must:
1. Be parseable as valid JSON (enforced by guided decoding)
2. Cite specific source clause IDs from the retrieved set
3. Have all cited sources verified against the actual retrieved clauses
4. Be semantically different from the input (cosine sim < 0.98)
5. Meet a confidence threshold (< 0.5 → "manual review recommended")

### 7. Ollama (Dev) / vLLM (Prod) — Same Client Code

Both expose OpenAI-compatible APIs. The `llm_client.py` uses the standard OpenAI SDK, so switching between dev and prod requires only changing `LLM_BASE_URL` and `LLM_MODEL` in `.env`. Zero code changes.

## Security Model

Even on a trusted network, defense-in-depth applies:
- Only nginx exposed externally (ports 80/443)
- All internal services on Docker bridge network
- JWT authentication on all API endpoints
- File upload validation (magic bytes, MIME, size limit)
- Input sanitization via Pydantic schemas
- Non-root containers, read-only filesystems where possible
- Secrets in `.env` with restricted permissions
- Dependency scanning via `pip-audit`
