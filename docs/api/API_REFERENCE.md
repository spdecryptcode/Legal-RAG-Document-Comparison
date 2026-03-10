# API Reference

Base URL: `http://localhost:8000/api/v1`

All endpoints require JWT authentication unless noted. Include the token in the `Authorization` header:
```
Authorization: Bearer <access_token>
```

---

## Authentication

### POST `/auth/login`

Login and receive JWT tokens.

**Request Body:**
```json
{
  "email": "admin@legalrag.local",
  "password": "your-password"
}
```

**Response (200):**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

### POST `/auth/refresh`

Refresh an expired access token.

**Request Body:**
```json
{
  "refresh_token": "eyJ..."
}
```

**Response (200):**
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

### POST `/auth/users`

Create a new user (admin only).

**Request Body:**
```json
{
  "email": "reviewer@legalrag.local",
  "password": "secure-password",
  "full_name": "Jane Doe",
  "role": "reviewer"
}
```

**Response (201):**
```json
{
  "id": "uuid",
  "email": "reviewer@legalrag.local",
  "full_name": "Jane Doe",
  "role": "reviewer",
  "is_active": true,
  "created_at": "2026-02-23T10:00:00Z"
}
```

---

## Contracts

### POST `/contracts/upload`

Upload a contract file for processing. Returns a job ID for tracking.

**Request:** `multipart/form-data`

| Field | Type | Required | Description |
|---|---|---|---|
| `file` | File | Yes | `.pdf` or `.docx` file (max 50MB) |
| `contract_type` | string | No | e.g., "NDA", "MSA", "Employment" |
| `jurisdiction` | string | No | e.g., "California", "UK" |

**Headers:**
- `X-Idempotency-Key: <uuid>` (optional, prevents duplicate processing)

**Response (202):**
```json
{
  "job_id": "uuid",
  "contract_id": "uuid",
  "status": "pending",
  "message": "Contract uploaded, processing started"
}
```

### GET `/contracts`

List all contracts with pagination and filtering.

**Query Parameters:**

| Param | Type | Default | Description |
|---|---|---|---|
| `cursor` | string | null | Cursor for pagination |
| `limit` | int | 20 | Results per page (max 100) |
| `contract_type` | string | null | Filter by type |
| `jurisdiction` | string | null | Filter by jurisdiction |
| `status` | string | null | Filter by processing status |
| `sort` | string | `-created_at` | Sort field (prefix `-` for desc) |

**Response (200):**
```json
{
  "items": [
    {
      "id": "uuid",
      "filename": "service-agreement-2026.pdf",
      "contract_type": "MSA",
      "jurisdiction": "Delaware",
      "effective_date": "2026-01-15",
      "parties": ["Acme Corp", "Widget Inc"],
      "status": "complete",
      "clause_count": 47,
      "high_risk_count": 3,
      "created_at": "2026-02-23T10:00:00Z"
    }
  ],
  "next_cursor": "abc123",
  "total_count": 156
}
```

### GET `/contracts/{id}`

Get contract detail with metadata.

**Response (200):**
```json
{
  "id": "uuid",
  "filename": "service-agreement-2026.pdf",
  "contract_type": "MSA",
  "jurisdiction": "Delaware",
  "effective_date": "2026-01-15",
  "parties": ["Acme Corp", "Widget Inc"],
  "status": "complete",
  "page_count": 24,
  "ingestion_version": "0.1.0",
  "metadata": {},
  "created_at": "2026-02-23T10:00:00Z",
  "updated_at": "2026-02-23T10:05:00Z"
}
```

### DELETE `/contracts/{id}`

Delete a contract along with all clauses, vectors, risk assessments, and redlines.

**Response (204):** No content

---

## Clauses

### GET `/contracts/{id}/clauses`

List all clauses for a contract.

**Query Parameters:**

| Param | Type | Default | Description |
|---|---|---|---|
| `clause_type` | string | null | Filter by clause type |
| `risk_level` | string | null | Filter by risk level (HIGH, MEDIUM, LOW) |
| `cursor` | string | null | Cursor for pagination |
| `limit` | int | 50 | Results per page |

**Response (200):**
```json
{
  "items": [
    {
      "id": "uuid",
      "section_title": "Confidentiality",
      "section_number": "4.2",
      "position_index": 12,
      "text": "The Receiving Party shall...",
      "token_count": 245,
      "clause_type": "confidentiality",
      "risk_level": "MEDIUM",
      "deviation_score": 0.23
    }
  ],
  "next_cursor": "def456",
  "total_count": 47
}
```

### GET `/clauses/{id}`

Get full clause detail including risk assessment and redline result if available.

**Response (200):**
```json
{
  "id": "uuid",
  "contract_id": "uuid",
  "section_title": "Confidentiality",
  "section_number": "4.2",
  "text": "The Receiving Party shall...",
  "token_count": 245,
  "clause_type": "confidentiality",
  "risk_assessment": {
    "risk_level": "MEDIUM",
    "deviation_score": 0.23,
    "is_novel": false,
    "risk_flags": [
      {
        "flag": "perpetual",
        "severity": "MEDIUM",
        "weight": 0.6,
        "explanation": "No time limitation on confidentiality obligation",
        "matched_text": "in perpetuity"
      }
    ],
    "similar_clauses": [
      {
        "clause_id": "uuid",
        "contract_id": "uuid",
        "similarity_score": 0.87,
        "text_preview": "The Receiving Party agrees to..."
      }
    ]
  },
  "redline_result": {
    "assessment": "needs_revision",
    "suggested_redline": "The Receiving Party shall maintain...",
    "changes": [...],
    "commentary": "The clause lacks a standard time limitation...",
    "source_references": ["contract_id:clause_id"],
    "confidence": 0.82
  }
}
```

---

## Search

### POST `/search`

Semantic search for similar clauses across all contracts.

**Request Body:**
```json
{
  "query": "indemnification clause with unlimited liability",
  "filters": {
    "clause_type": "indemnification",
    "jurisdiction": "California",
    "contract_type": "MSA",
    "date_from": "2024-01-01",
    "date_to": "2026-12-31"
  },
  "top_k": 10
}
```

**Response (200):**
```json
{
  "results": [
    {
      "clause_id": "uuid",
      "contract_id": "uuid",
      "text": "The Supplier shall indemnify...",
      "section_title": "Indemnification",
      "clause_type": "indemnification",
      "similarity_score": 0.91,
      "metadata": {
        "contract_type": "MSA",
        "jurisdiction": "California"
      }
    }
  ],
  "retrieval_metadata": {
    "search_type": "hybrid",
    "filters_applied": ["clause_type", "jurisdiction"],
    "total_candidates": 1247
  }
}
```

---

## Analysis

### POST `/contracts/{id}/analyze`

Run full risk analysis on all clauses in a contract. Async — returns job ID.

**Response (202):**
```json
{
  "job_id": "uuid",
  "status": "pending",
  "message": "Analysis started for 47 clauses"
}
```

### POST `/clauses/{id}/redline`

Generate LLM redline for a single clause. Async — returns job ID.

**Response (202):**
```json
{
  "job_id": "uuid",
  "status": "pending"
}
```

### POST `/clauses/{id}/redline/stream`

Generate LLM redline with Server-Sent Events streaming. Tokens appear in real-time.

**Response:** `text/event-stream`
```
data: {"token": "The"}
data: {"token": " Supplier"}
data: {"token": " shall"}
...
data: {"done": true, "result": {...full redline JSON...}}
```

### POST `/contracts/{id}/redline`

Generate redlines for all clauses in a contract. Async — returns job ID.

**Response (202):**
```json
{
  "job_id": "uuid",
  "status": "pending",
  "message": "Redline generation started for 47 clauses"
}
```

---

## Jobs

### GET `/jobs/{id}`

Get job status and progress.

**Response (200):**
```json
{
  "id": "uuid",
  "job_type": "redline",
  "contract_id": "uuid",
  "status": "running",
  "progress": 0.45,
  "created_at": "2026-02-23T10:00:00Z",
  "completed_at": null
}
```

### WebSocket `/ws/jobs/{id}`

Real-time job progress via WebSocket.

**Messages received:**
```json
{"progress": 0.45, "current_clause": 21, "total_clauses": 47}
{"progress": 1.0, "status": "completed"}
```

---

## Export

### POST `/export/{contract_id}`

Export analysis results.

**Request Body:**
```json
{
  "format": "json",
  "scope": "full",
  "include_redlines": true,
  "include_risk_flags": true
}
```

| Field | Options |
|---|---|
| `format` | `json`, `csv`, `pdf` |
| `scope` | `full`, `high_risk_only`, `risk_report` |

**Response (200):**
```json
{
  "download_url": "http://localhost:9000/exports/...",
  "expires_in": 3600,
  "filename": "analysis-report-2026-02-23.json"
}
```

---

## Health

### GET `/health` (No auth required)

**Response (200):**
```json
{
  "status": "healthy",
  "version": "0.1.0",
  "services": {
    "postgres": "ok",
    "redis": "ok",
    "qdrant": "ok",
    "minio": "ok",
    "llm": "ok"
  }
}
```

### GET `/health/ready` (No auth required)

Returns 200 if ready to serve, 503 if not. Used as readiness probe.

---

## Error Responses

All errors follow this format:

```json
{
  "error": "ContractNotFoundError",
  "detail": "No contract with ID: abc-123",
  "request_id": "uuid"
}
```

| Status | Meaning |
|---|---|
| 400 | Invalid request (validation failure) |
| 401 | Not authenticated |
| 403 | Not authorized |
| 404 | Resource not found |
| 409 | Conflict (duplicate) |
| 413 | File too large |
| 422 | Unprocessable entity |
| 429 | Rate limit exceeded |
| 500 | Internal server error |
| 503 | Service unavailable (dependency down) |
