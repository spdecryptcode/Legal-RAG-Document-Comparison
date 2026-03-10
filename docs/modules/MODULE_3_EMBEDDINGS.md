# Module 3: Clause-Level Embeddings

## Purpose

Convert each clause into a dense vector representation for semantic search. Store embeddings in Qdrant with metadata for filtered retrieval.

## File

`backend/app/services/embedding.py`

## Model

**BAAI/bge-large-en-v1.5** (1024 dimensions)

- Instruction-tuned: supports query/document prefixes for better retrieval
- Strong out-of-box performance on legal text
- 1024-dim = optimal quality/cost tradeoff
- Fine-tuning on legal corpus planned for v2

## Embedding Pipeline

### 1. Text Preparation

```python
input_text = f"{INSTRUCTION_PREFIX}{normalized_clause_text}"
# INSTRUCTION_PREFIX = "Represent this legal clause for retrieval: "
```

- Unicode NFC normalization
- Collapse whitespace
- **NO lowercasing, NO punctuation removal**
- Instruction prefix required by BGE models

### 2. Embedding Cache (Hash-Based Dedup)

Before generating an embedding:
1. Compute `embedding_hash = SHA-256(instruction + normalized_text)`
2. Check if this hash already exists in Qdrant (via payload filter)
3. If found → skip embedding, reuse existing vector
4. If not found → generate new embedding

This prevents re-embedding identical clauses on re-upload or reprocessing.

### 3. Model Runtime

**ONNX Runtime on CPU** (avoids GPU contention with LLM):

- Model converted to ONNX via `optimum` at build time
- Quantized to INT8 for 2x throughput with minimal quality loss
- Thread pool tuned: `intra_op_num_threads=4`, `inter_op_num_threads=2`
- Expected throughput: ~150-200 clauses/sec on 8-core CPU

### 4. Model Preloading

Model loaded in Celery worker's `worker_init` signal at startup. Eliminates 10-15 second cold start on first task.

### 5. Batch Processing

```python
embeddings = model.encode(
    texts,
    batch_size=64,
    normalize_embeddings=True,  # Unit length for cosine similarity
    show_progress_bar=True,
)
```

### 6. Storage

Batch upsert to Qdrant (up to 1000 points per request):

```python
PointStruct(
    id=clause_id,
    vector=embedding.tolist(),
    payload={
        "contract_id": str,
        "clause_type": str,
        "section_title": str,
        "jurisdiction": str,
        "contract_type": str,
        "effective_date": str,  # ISO format
        "token_count": int,
        "position_index": int,
        "embedding_hash": str,
    }
)
```

### 7. Model Versioning

- `embedding_model_version` stored per clause in PostgreSQL
- When model changes → run `scripts/rebuild_embeddings.py`
- Script processes in batches of 1000 with checkpoint/resume support
- Old vectors replaced atomically per collection

## Configuration

| Setting | Default | Description |
|---|---|---|
| `EMBEDDING_MODEL` | `BAAI/bge-large-en-v1.5` | Model name/path |
| `EMBEDDING_DEVICE` | `cpu` | Device (cpu/cuda) |
| `EMBEDDING_BATCH_SIZE` | 64 | Encode batch size |
| `EMBEDDING_INSTRUCTION` | `Represent this legal clause for retrieval: ` | BGE instruction prefix |
| `ONNX_THREADS_INTRA` | 4 | ONNX intra-op threads |
| `ONNX_THREADS_INTER` | 2 | ONNX inter-op threads |

## Dependencies

- `sentence-transformers`
- `onnxruntime`
- `optimum` (ONNX conversion)
- `qdrant-client`
