# Module 4: Vector Database & Retrieval Layer

## Purpose

Efficient, accurate semantic retrieval of similar historical clauses given a new clause.

## Files

- `backend/app/services/retrieval.py` — Retrieval logic
- `backend/app/clients/qdrant_client.py` — Qdrant wrapper

## Qdrant Configuration

| Setting | Value | Rationale |
|---|---|---|
| Collection | `legal_clauses` | Single collection for all clauses |
| Vector size | 1024 | BGE-large output dimensions |
| Distance | Cosine | Magnitude-invariant, standard for embeddings |
| HNSW m | 16 | Good default for corpus sizes up to millions |
| HNSW ef_construct | 200 | Higher for better recall (built once) |
| On-disk payload | Enabled | Keeps RAM for vectors only |

### Payload Indexes (Critical for Filter Performance)

- `contract_type` — keyword index
- `jurisdiction` — keyword index
- `clause_type` — keyword index
- `effective_date` — datetime range index
- `contract_id` — keyword index (for excluding self-matches)

## Retrieval Pipeline

### Step 1: Query Embedding

Embed the input clause using the same BGE model with the same instruction prefix:
```
"Represent this legal clause for retrieval: {clause_text}"
```

### Step 2: Metadata Filters

Constructed from request parameters:
```python
filters = models.Filter(must=[
    FieldCondition(key="clause_type", match=MatchValue(value="termination")),
    FieldCondition(key="jurisdiction", match=MatchValue(value="California")),
    FieldCondition(key="contract_id", match=MatchExcept(exclude=[current_contract_id])),
])
```

### Step 3: Hybrid Search

Two parallel searches:
- **Dense**: Qdrant vector search with filters → top-20
- **Sparse**: BM25 sparse vectors (Qdrant native support) → top-20

Results merged via **Reciprocal Rank Fusion (RRF)**:
```
RRF_score(d) = Σ 1 / (k + rank_i(d))
```
where `k = 60` (standard RRF constant)

### Step 4: MMR Re-Ranking (Optimized)

From the fused top-20, select top-N (default 5) using Maximal Marginal Relevance:

```
score(d) = λ * sim(query, d) - (1-λ) * max(sim(d, d_selected))
```

**Optimizations:**
- Pre-filter by `clause_type` before MMR (reduces candidate set)
- Compute pairwise similarities as **numpy matrix operation** (not loop)
- `λ = 0.7` (configurable) — balances relevance vs diversity

### Step 5: Caching

Redis cache with TTL = 1 hour:
- Key: `SHA-256(query_text + sorted_filter_params)`
- Expected cache hit rate: ~30-40% for repetitive clause types

## Graceful Degradation

If Qdrant is unreachable:
- Return empty results with `retrieval_status: "unavailable"` warning
- Downstream modules continue in degraded mode:
  - Comparison: keyword-only risk detection
  - LLM redlining: returns `"insufficient_precedent"`
- System does NOT crash
- Degradation is logged and alerted

## Response Format

```python
RetrievalResult:
    query_clause_id: UUID
    results: list[
        {
            clause_id: UUID,
            contract_id: UUID,
            text: str,
            section_title: str,
            similarity_score: float,
            clause_type: str,
            metadata: dict,
        }
    ]
    retrieval_metadata: {
        search_type: "hybrid" | "dense_only" | "cache_hit",
        filters_applied: list[str],
        total_candidates: int,
        retrieval_status: "ok" | "unavailable",
    }
```

## Performance Targets

| Metric | Target |
|---|---|
| p50 latency | < 100ms |
| p99 latency | < 500ms |
| Recall@5 | > 0.80 |
| Cache hit rate | ~30-40% |

## Configuration

| Setting | Default | Description |
|---|---|---|
| `RETRIEVAL_TOP_K` | 20 | Candidates before MMR |
| `RETRIEVAL_FINAL_K` | 5 | Results after MMR |
| `MMR_LAMBDA` | 0.7 | Relevance vs diversity balance |
| `RETRIEVAL_CACHE_TTL` | 3600 | Cache TTL in seconds |
| `NOVELTY_THRESHOLD` | 0.60 | Below this = novel clause |
