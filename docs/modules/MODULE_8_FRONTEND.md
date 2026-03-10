# Module 8: React + Tailwind Frontend

## Purpose

Production UI for uploading contracts, reviewing clauses with risk indicators, viewing AI-generated redlines, and exporting results. 50+ internal users.

## Directory

`frontend/src/`

## Tech Stack

| Tool | Purpose |
|---|---|
| React 18 | UI framework |
| Tailwind CSS | Utility-first styling |
| Vite | Build tool + dev server |
| React Router | Client-side routing |
| TanStack Query | Server state management |
| react-diff-viewer-continued | Side-by-side clause diffs |
| @tanstack/react-virtual | Virtual scrolling for large lists |
| recharts | Dashboard charts |
| react-dropzone | File upload |
| axios | HTTP client |

## Pages

### 1. Login (`/login`)
- Email + password form
- JWT token stored in memory (not localStorage)
- Auto-refresh before expiry

### 2. Dashboard (`/`)
- Stats cards: total contracts, clauses, pending review, high-risk count
- Recent uploads list
- Quick upload dropzone

### 3. Contract Upload (`/upload`)
- Drag-and-drop zone (multi-file)
- Optional metadata form (contract type, jurisdiction)
- Upload progress bars
- Job status via WebSocket

### 4. Contract Detail (`/contracts/:id`)
- Metadata header
- Clause table with columns: section, type, risk level (color-coded badge), deviation score
- Virtual scrolling (handles 500+ clauses without browser freeze)
- Filter by risk level, clause type
- Sort by position, risk, deviation score

### 5. Clause Analysis (`/contracts/:id/clauses/:clauseId`)
- Left pane: original clause with risk flags highlighted inline
- Right pane: suggested redline (green additions, red deletions)
- Streaming redline display via SSE
- Commentary section with source references (clickable)
- Accept / Reject / Modify buttons

### 6. Search (`/search`)
- Free-text semantic search
- Filter sidebar: contract type, jurisdiction, date range, clause type
- Results with similarity scores and preview snippets

### 7. Export (modal)
- Format selection: JSON, CSV, PDF
- Scope: full contract, high-risk only, risk report
- Download via pre-signed URL from MinIO

## Key Optimizations

### Virtual Scrolling
`@tanstack/react-virtual` for clause tables — only renders visible rows in the DOM. Smooth scrolling regardless of clause count.

### WebSocket for Job Progress
`hooks/useWebSocket.ts` connects to `/api/v1/ws/jobs/{id}`. Celery worker publishes progress to Redis pub/sub → FastAPI pushes to frontend. Instant updates, no polling.

### SSE for Streaming Redlines
`hooks/useSSE.ts` connects to `/api/v1/clauses/{id}/redline/stream`. LLM tokens appear in real-time in the RedlinePanel component.

### React Query
All API calls go through TanStack Query:
- Automatic caching and deduplication
- Background refetching
- Optimistic updates for user actions
- Retry on failure
