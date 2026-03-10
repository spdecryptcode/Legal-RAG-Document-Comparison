"""Module 3: Embedding Service.

Generates dense embeddings using ONNX-optimized BGE-large-en-v1.5.
Includes embedding caching to avoid re-computing identical texts.
"""

import hashlib
import threading

import numpy as np
import structlog
from qdrant_client.models import PointStruct, SparseVector

from app.clients.redis import redis_client
from app.clients.vector import vector_client
from app.config import settings
from app.utils.hashing import embedding_cache_key
from app.utils.text import prepare_for_embedding

logger = structlog.get_logger(__name__)

# Thread lock for ONNX inference (not thread-safe by default)
_model_lock = threading.Lock()

# In-memory embedding cache: hash(text) -> embedding vector
_embedding_cache: dict[str, list[float]] = {}
_CACHE_MAX_SIZE = 4096


class EmbeddingService:
    """Generate and manage clause embeddings."""

    def __init__(self) -> None:
        self._model = None
        self._tokenizer = None

    def _load_model(self) -> None:
        """Lazy-load the embedding model."""
        if self._model is not None:
            return

        with _model_lock:
            if self._model is not None:
                return

            logger.info("loading_embedding_model", model=settings.embedding_model)

            try:
                # Try ONNX first for CPU optimization
                from optimum.onnxruntime import ORTModelForFeatureExtraction
                from transformers import AutoTokenizer
                import onnxruntime as ort

                # Configure ONNX thread pool for optimal CPU performance
                sess_options = ort.SessionOptions()
                sess_options.intra_op_num_threads = settings.onnx_threads_intra
                sess_options.inter_op_num_threads = settings.onnx_threads_inter
                sess_options.graph_optimization_level = (
                    ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                )

                self._tokenizer = AutoTokenizer.from_pretrained(
                    settings.embedding_model
                )
                self._model = ORTModelForFeatureExtraction.from_pretrained(
                    settings.embedding_model,
                    export=True,
                    session_options=sess_options,
                )
                self._use_onnx = True
                logger.info(
                    "embedding_model_loaded",
                    backend="onnx",
                    intra_threads=settings.onnx_threads_intra,
                    inter_threads=settings.onnx_threads_inter,
                )
            except ImportError:
                # Fallback to sentence-transformers
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(settings.embedding_model)
                self._use_onnx = False
                logger.info("embedding_model_loaded", backend="sentence-transformers")

    def preload(self) -> None:
        """Eagerly load the model (call at startup to avoid cold-start latency)."""
        self._load_model()
        logger.info("embedding_model_preloaded")

    def embed_text(self, text: str) -> list[float]:
        """Generate a dense embedding for a single text.

        Uses hash-based dedup cache: identical texts return cached embeddings
        without re-computing.
        """
        self._load_model()
        prepared = prepare_for_embedding(text)

        # Check in-memory embedding cache (hash-based dedup)
        cache_key = embedding_cache_key(prepared, settings.embedding_instruction)
        if cache_key in _embedding_cache:
            return _embedding_cache[cache_key]

        if hasattr(self, "_use_onnx") and self._use_onnx:
            result = self._embed_onnx_batch([prepared])[0]
        else:
            result = self._embed_sentence_transformer(prepared)

        # Store in cache (evict oldest if full)
        if len(_embedding_cache) >= _CACHE_MAX_SIZE:
            # Remove ~25% of entries to amortise eviction cost
            keys_to_remove = list(_embedding_cache.keys())[: _CACHE_MAX_SIZE // 4]
            for k in keys_to_remove:
                del _embedding_cache[k]
        _embedding_cache[cache_key] = result
        return result

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for a batch of texts.

        Uses hash-based dedup: skips re-embedding for texts already in cache.
        """
        self._load_model()
        prepared = [prepare_for_embedding(t) for t in texts]

        # Check cache for each text
        results: list[list[float] | None] = []
        uncached_indices: list[int] = []
        uncached_texts: list[str] = []

        for i, text in enumerate(prepared):
            cache_key = embedding_cache_key(text, settings.embedding_instruction)
            cached = _embedding_cache.get(cache_key)
            if cached is not None:
                results.append(cached)
            else:
                results.append(None)
                uncached_indices.append(i)
                uncached_texts.append(text)

        if uncached_texts:
            if hasattr(self, "_use_onnx") and self._use_onnx:
                new_embeddings = self._embed_onnx_batch(uncached_texts)
            else:
                new_embeddings = self._embed_sentence_transformer_batch(uncached_texts)

            for idx, emb in zip(uncached_indices, new_embeddings):
                results[idx] = emb
                # Cache the new embedding
                cache_key = embedding_cache_key(prepared[idx], settings.embedding_instruction)
                if len(_embedding_cache) < _CACHE_MAX_SIZE:
                    _embedding_cache[cache_key] = emb

        logger.debug(
            "embed_batch_complete",
            total=len(texts),
            cached=len(texts) - len(uncached_texts),
            computed=len(uncached_texts),
        )
        return results  # type: ignore[return-value]

    def _embed_onnx_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for a batch of texts using ONNX model.

        Tokenises the full batch in one call and runs a single ONNX forward
        pass for throughput.
        """
        with _model_lock:
            inputs = self._tokenizer(
                texts,
                return_tensors="np",
                padding=True,
                truncation=True,
                max_length=512,
            )
            outputs = self._model(**inputs)
            # Mean pooling over token embeddings (batch × seq × dim → batch × dim)
            # Use attention_mask to ignore padding tokens
            mask = inputs["attention_mask"]  # (batch, seq)
            hidden = outputs.last_hidden_state  # (batch, seq, dim)
            mask_expanded = np.expand_dims(mask, axis=-1)  # (batch, seq, 1)
            summed = np.sum(hidden * mask_expanded, axis=1)  # (batch, dim)
            counts = np.clip(mask.sum(axis=1, keepdims=True), a_min=1, a_max=None)
            embeddings = summed / counts
            # L2-normalise each vector
            norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
            norms = np.clip(norms, a_min=1e-8, a_max=None)
            embeddings = embeddings / norms
            return embeddings.tolist()

    def _embed_sentence_transformer(self, text: str) -> list[float]:
        """Generate embedding using sentence-transformers."""
        embedding = self._model.encode(
            text, normalize_embeddings=True, show_progress_bar=False
        )
        return embedding.tolist()

    def _embed_sentence_transformer_batch(
        self, texts: list[str]
    ) -> list[list[float]]:
        """Batch embedding with sentence-transformers."""
        embeddings = self._model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
            batch_size=settings.embedding_batch_size,
        )
        return embeddings.tolist()

    def generate_sparse_vector(self, text: str) -> SparseVector:
        """Generate a simple BM25-style sparse vector from text.

        Uses term frequency as a lightweight sparse representation.
        """
        words = text.lower().split()
        term_freq: dict[int, float] = {}

        for word in words:
            # Simple hash-based index
            idx = hash(word) % 30000  # vocabulary size
            if idx < 0:
                idx += 30000
            term_freq[idx] = term_freq.get(idx, 0) + 1.0

        # Log-scale TF
        indices = sorted(term_freq.keys())
        values = [float(np.log1p(term_freq[i])) for i in indices]

        return SparseVector(indices=indices, values=values)

    async def embed_and_store_clauses(
        self,
        clauses: list,
        contract_id: str,
        contract_filename: str | None = None,
    ) -> list[str]:
        """Embed multiple clauses and upsert into Qdrant.

        Args:
            clauses: List of Clause ORM objects or dicts with 'id', 'text', 'clause_type', 'clause_label'
            contract_id: Parent contract ID
            contract_filename: Optional filename for logging

        Returns:
            List of Qdrant point IDs
        """
        self._load_model()

        # Normalize: support both ORM objects and dicts
        def _get(obj, attr):
            return getattr(obj, attr, None) or (obj[attr] if isinstance(obj, dict) else None)

        points = []
        point_ids = []

        # Batch embed for efficiency
        texts = [_get(c, "text") for c in clauses]
        embeddings = self.embed_batch(texts)

        for clause, embedding in zip(clauses, embeddings):
            point_id = _get(clause, "id")
            text = _get(clause, "text")
            sparse = self.generate_sparse_vector(text)

            point = PointStruct(
                id=point_id,
                vector={
                    "dense": embedding,
                    "sparse": sparse,
                },
                payload={
                    "clause_id": point_id,
                    "contract_id": contract_id,
                    "clause_type": _get(clause, "clause_type"),
                    "clause_label": _get(clause, "clause_label"),
                    "text_preview": text[:500],
                },
            )
            points.append(point)
            point_ids.append(point_id)

        # Upsert in batches (larger batches = fewer round-trips)
        vector_client.upsert_points(points, batch_size=500)

        logger.info(
            "clauses_embedded_and_stored",
            contract_id=contract_id,
            count=len(points),
        )
        return point_ids


# Singleton
embedding_service = EmbeddingService()
