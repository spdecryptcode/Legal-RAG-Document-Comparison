# Module 5: Comparison & Risk Detection

## Purpose

Identify deviations from historical standard clauses and flag risks. Compare new clauses against retrieved precedent using semantic similarity, token-level diffs, and configurable keyword-based risk flags.

## File

`backend/app/services/comparison.py`

## Input

- New clause (from segmentation)
- Top-N retrieved similar clauses (from retrieval)

## Output

```python
RiskAssessment:
    clause_id: UUID
    clause_type: str
    risk_level: HIGH | MEDIUM | LOW
    deviation_score: float              # 1 - max_similarity
    is_novel: bool                      # No precedent found
    risk_flags: list[RiskFlag]
    similar_clauses: list[SimilarClause]
    requires_manual_review: bool
```

## Comparison Pipeline

### 1. Same-Type Filtering

Only compare against clauses with matching `clause_type`. If retrieval returned cross-type results (e.g., a termination clause matched with a governing law clause), those are demoted in ranking.

### 2. Semantic Similarity Scoring

Cosine similarity scores from retrieval are used directly. Risk thresholds are **configurable per clause type** in `config/risk_keywords.yaml`:

```yaml
similarity_thresholds:
  default:
    high_risk_below: 0.70
    medium_risk_below: 0.85
  indemnification:
    high_risk_below: 0.75
    medium_risk_below: 0.90
  termination:
    high_risk_below: 0.72
    medium_risk_below: 0.87
```

| Score Range | Risk Level |
|---|---|
| Below `high_risk_below` | HIGH |
| Between thresholds | MEDIUM |
| Above `medium_risk_below` | LOW |

### 3. Sentence-Then-Token Diff

Optimized two-level diff (5-10x faster than pure token-level for long clauses):

1. Split both clauses into sentences (spaCy sentencizer)
2. Diff at sentence level (`difflib.SequenceMatcher`)
3. For changed sentences only → token-level diff
4. Produce structured diff with opcodes: `insert`, `delete`, `replace`, `equal`

Output is structured for frontend rendering (additions in green, deletions in red).

### 4. Novelty Detection

If **no** retrieved clause has similarity > 0.60:
- Flag `is_novel = true`
- Set `requires_manual_review = true`
- Commentary: "No historical precedent found — manual review required"

### 5. Keyword Risk Flags

Keywords loaded from `config/risk_keywords.yaml` — editable by the legal team without code changes:

```yaml
risk_keywords:
  - phrase: "unlimited liability"
    severity: HIGH
    weight: 1.0
    explanation: "No cap on liability exposure"
  - phrase: "sole discretion"
    severity: MEDIUM
    weight: 0.7
    explanation: "Unilateral decision-making power"
```

Each match produces a `RiskFlag`:
```python
RiskFlag:
    flag: str               # Matched phrase
    severity: HIGH | MEDIUM
    weight: float
    explanation: str
    matched_text: str       # Context around match
```

**Compound risk scoring**: `total_risk = Σ(keyword_weight × match_count)`

### 6. Final Risk Level

Highest of:
- Similarity-based risk level
- Severity of any triggered keyword risk flags
- `HIGH` if `is_novel` is true

## Configuration

All thresholds and keywords in `config/risk_keywords.yaml` — no hardcoded values in code.

## Error Handling

Comparison is CPU-bound and fast. If retrieval returned empty (Qdrant unavailable), comparison runs in degraded mode:
- Keyword-only risk detection (no similarity scoring or diff)
- Risk assessment still produced with `retrieval_status: "unavailable"` flag
