# Module 7: API Layer (FastAPI)

## Purpose

RESTful API exposing all system capabilities with authentication, rate limiting, compression, idempotency, and structured error handling.

## Files

- `backend/app/main.py` — App factory
- `backend/app/api/v1/` — All route handlers
- `backend/app/api/middleware.py` — Custom middleware

## Middleware Stack

Applied to every request (order matters):

1. **Request ID** — Generate UUID, inject into structlog context
2. **GZip Compression** — Compress responses > 500 bytes (~80% reduction on clause lists)
3. **Rate Limiting** — `slowapi`: 100/min uploads, 1000/min reads
4. **CORS** — Restrict to frontend origin only
5. **Idempotency** — `X-Idempotency-Key` header → Redis store (1hr TTL)

## Endpoints

See [API Reference](../api/API_REFERENCE.md) for full request/response documentation.

### Sync Endpoints (< 1 second)
- Contract/clause list, detail, search
- Job status
- Health checks
- Auth login/refresh

### Async Endpoints (return job_id)
- Contract upload + processing
- Full contract analysis
- Redline generation (single or full contract)

### Streaming
- `POST /clauses/{id}/redline/stream` — SSE for real-time redline tokens

### WebSocket
- `WS /ws/jobs/{id}` — Real-time job progress updates

## Authentication

JWT-based, self-managed:
- RS256 signing (or HS256 in dev)
- Access token: 30 min expiry
- Refresh token: 7 day expiry, stored in Redis (revocable)
- `get_current_user` dependency on all protected routes
- Admin creates users via CLI script

## Error Handling

Global exception handler maps custom exceptions to HTTP responses:

```python
LegalRAGError       → 500
FileValidationError → 400
FileTooLargeError   → 413
DuplicateContract   → 409
NotFoundError       → 404
AuthenticationError → 401
RetrievalError      → 503
LLMError            → 502
```

All errors return:
```json
{
  "error": "ErrorClassName",
  "detail": "Human-readable explanation",
  "request_id": "uuid"
}
```

## Pagination

Cursor-based (not offset) for scalability:
- Response includes `next_cursor` for next page
- Stable under concurrent inserts
- No `COUNT(*)` queries (expensive on large tables)
