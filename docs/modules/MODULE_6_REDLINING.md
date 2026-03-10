# Module 6: LLM Redlining & Reasoning

## Purpose

Generate AI-assisted redline suggestions grounded in retrieved precedent. Every suggestion must cite specific source clause IDs — no hallucinated language.

## Files

- `backend/app/services/redline.py` — Redline generation logic
- `backend/app/clients/llm_client.py` — LLM client (OpenAI SDK)

## LLM Setup

| Environment | Runtime | Model | Hardware |
|---|---|---|---|
| Local Dev | Ollama | `llama3.3` | Apple Metal GPU |
| Production | vLLM | `Llama-3.3-8B-Instruct-AWQ` | NVIDIA A10G |

Both expose OpenAI-compatible APIs. The client uses the standard `openai` Python SDK — **zero code changes** between environments. Only `.env` differs.

## Prompt Strategy

### System Message (Fixed)

```
You are a legal contract review AI. You MUST ground ALL suggestions
in the retrieved precedent clauses provided below. DO NOT invent or
hallucinate language not supported by the precedent. If insufficient
precedent exists, state "insufficient precedent" rather than guessing.
Output valid JSON only matching the provided schema.
```

### User Message (Per Clause)

```
## New Clause Under Review
Clause ID: {clause_id}
Section: {section_title}
Type: {clause_type}
Text: {new_clause_text}

## Risk Assessment
Risk Level: {risk_level}
Deviation Score: {deviation_score}
Risk Flags: {risk_flags_list}

## Retrieved Historical Precedent (ranked by similarity)
1. [Contract: {cid_1}, Clause: {clid_1}, Similarity: {sim_1}]
   "{clause_1_text}"
2. [Contract: {cid_2}, Clause: {clid_2}, Similarity: {sim_2}]
   "{clause_2_text}"

## Task
1. Analyze deviations between the new clause and historical standards
2. If deviations warrant changes, suggest alternative language grounded in precedent
3. Provide brief legal commentary explaining each suggestion
4. Cite specific precedent clause IDs for every suggestion
5. If the clause is acceptable as-is, state that explicitly
```

## Output Schema

Enforced by guided decoding (vLLM `guided_json`) or JSON response format (Ollama):

```json
{
  "clause_id": "uuid",
  "assessment": "acceptable | needs_revision | high_risk | insufficient_precedent",
  "suggested_redline": "The Supplier shall...",
  "changes": [
    {
      "type": "addition | deletion | modification",
      "original_text": "...",
      "suggested_text": "...",
      "rationale": "...",
      "source_references": ["contract_id:clause_id"]
    }
  ],
  "commentary": "The clause lacks a standard limitation...",
  "risk_flags": ["unlimited_liability"],
  "source_references": ["contract_id:clause_id"],
  "confidence": 0.82
}
```

## Optimizations

### 1. Prompt Prefix Caching

System prompt is identical across all clauses. Both runtimes cache the KV state:
- **vLLM**: `--enable-prefix-caching` flag (~30% speedup after first clause)
- **Ollama**: Built-in prompt caching by default

### 2. Batch Clause Processing

Group 3-4 related clauses (same section) into one prompt:
- Reduces per-clause overhead by ~40%
- Within context budget: system (~500) + 4 clauses × ~500 + retrieved × ~500 + output (~2000) ≈ 6000 tokens

### 3. Streaming Output (SSE)

Endpoint: `POST /api/v1/clauses/{id}/redline/stream`
- Uses `StreamingResponse` with Server-Sent Events
- Tokens appear in frontend in real-time
- User sees results immediately instead of waiting 10-20 seconds

### 4. Structured Output Enforcement

- **vLLM**: `guided_json` parameter with JSON schema → guaranteed valid JSON
- **Ollama**: `response_format={"type": "json_object"}` + post-parsing validation

## Post-Validation Pipeline

Every LLM response is validated before storage:

1. **JSON parsing**: Must parse successfully (should always succeed with guided decoding)
2. **Source reference validation**: Every ID in `source_references` must exist in the retrieved clause set. Invalid refs are stripped with a warning. If ALL stripped → assessment set to `"insufficient_precedent"`
3. **Semantic diff check**: `suggested_redline` must be semantically different from input (cosine sim < 0.98). Identical suggestions rejected.
4. **Confidence threshold**: If `confidence < 0.5` → append "low confidence — manual review recommended"
5. **Logging**: Full prompt + response + prompt_hash stored for auditability and reproducibility

## Generation Parameters

| Parameter | Value | Rationale |
|---|---|---|
| temperature | 0.1 | Near-deterministic for grounded output |
| top_p | 0.9 | Standard for factual generation |
| max_tokens | 2048 | Sufficient for structured output |

## Async Execution

Redline generation runs as a Celery task:
- Single clause: `POST /clauses/{id}/redline` → job_id
- Full contract: `POST /contracts/{id}/redline` → job_id (processes all clauses sequentially within sections, batched)
- Progress tracked via Redis pub/sub → WebSocket to frontend
- Expected throughput: ~2-4 clauses/sec (8B model on A10G)

## Error Handling

| Error | Response |
|---|---|
| LLM timeout | Retry once, then mark "manual review needed" |
| Invalid JSON output | Retry once, then mark "LLM output validation failed" |
| All source refs invalid | Set assessment to "insufficient_precedent" |
| LLM service down | Return error, don't fallback to hallucination |
