"""Module 4: Retrieval Service.

Implements hybrid dense + sparse search with Reciprocal Rank Fusion (RRF)
and client-side Maximal Marginal Relevance (MMR) for diversity.

Falls back to PostgreSQL full-text search when Qdrant is unavailable.
"""

import time

import structlog
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.redis import redis_client
from app.clients.vector import vector_client
from app.config import settings
from app.models.clause import Clause
from app.models.contract import Contract
from app.schemas.retrieval import SearchResult
from app.services.embeddings import embedding_service
from app.utils.exceptions import RetrievalUnavailableError

logger = structlog.get_logger(__name__)


class RetrievalService:
    """Hybrid semantic search with RRF fusion and MMR diversity."""

    async def _sql_text_search(
        self,
        query: str,
        top_k: int = 10,
        clause_type: str | None = None,
        contract_ids: list[str] | None = None,
        session: AsyncSession | None = None,
    ) -> list[SearchResult]:
        """Fallback: PostgreSQL full-text + ILIKE search when Qdrant is unavailable."""
        if not session:
            logger.warning("sql_search_no_session")
            return []

        start = time.monotonic()

        # Build base query joining clauses with contracts
        stmt = (
            select(
                Clause.id,
                Clause.contract_id,
                Clause.clause_type,
                Clause.clause_label,
                Clause.text,
                Clause.section_number,
                Clause.page_number,
                Contract.filename,
            )
            .join(Contract, Clause.contract_id == Contract.id)
        )

        # Apply clause_type filter
        if clause_type:
            stmt = stmt.where(Clause.clause_type == clause_type)

        # Apply contract_ids filter
        if contract_ids:
            stmt = stmt.where(Clause.contract_id.in_(contract_ids))

        # Split query into words for search
        query_words = [w.strip() for w in query.split() if len(w.strip()) >= 2]

        if query_words:
            # Try PostgreSQL full-text search with ts_rank for scoring
            ts_query = func.plainto_tsquery("english", query)
            ts_vector = func.to_tsvector("english", Clause.text)
            ts_rank = func.ts_rank(ts_vector, ts_query)

            # Also add ILIKE fallback for each word
            ilike_conditions = [
                Clause.text.ilike(f"%{word}%") for word in query_words
            ]
            label_conditions = [
                Clause.clause_label.ilike(f"%{word}%") for word in query_words
            ]

            # Match: full-text OR any ILIKE word match
            stmt = stmt.where(
                or_(
                    ts_vector.op("@@")(ts_query),
                    *ilike_conditions,
                    *label_conditions,
                )
            )

            # Order by full-text rank (descending), then by ILIKE relevance
            stmt = stmt.order_by(ts_rank.desc())
        else:
            # No useful words — just return recent clauses
            stmt = stmt.order_by(Clause.created_at.desc())

        stmt = stmt.limit(top_k)

        result = await session.execute(stmt)
        rows = result.all()

        elapsed = (time.monotonic() - start) * 1000

        search_results = []
        for i, row in enumerate(rows):
            # Simple score based on position (1.0 for top, decreasing)
            score = round(max(0.5, 1.0 - (i * 0.05)), 4)

            # Generate highlights — find query word matches in text
            highlights = []
            text_lower = row.text.lower() if row.text else ""
            for word in query_words:
                idx = text_lower.find(word.lower())
                if idx >= 0:
                    start_h = max(0, idx - 40)
                    end_h = min(len(row.text), idx + len(word) + 40)
                    snippet = row.text[start_h:end_h].strip()
                    if start_h > 0:
                        snippet = "..." + snippet
                    if end_h < len(row.text):
                        snippet = snippet + "..."
                    highlights.append(snippet)

            search_results.append(
                SearchResult(
                    clause_id=str(row.id),
                    contract_id=str(row.contract_id),
                    contract_filename=row.filename or "Unknown",
                    clause_type=row.clause_type or "unknown",
                    clause_label=row.clause_label or "",
                    text=row.text or "",
                    score=score,
                    section_number=row.section_number,
                    page_number=row.page_number,
                    highlights=highlights[:3],
                )
            )

        logger.info(
            "sql_text_search_complete",
            query=query[:50],
            results=len(search_results),
            elapsed_ms=round(elapsed, 1),
        )
        return search_results

    async def search(
        self,
        query: str,
        top_k: int = 10,
        clause_type: str | None = None,
        contract_ids: list[str] | None = None,
        score_threshold: float = 0.5,
        use_hybrid: bool = True,
        session: AsyncSession | None = None,
    ) -> list[SearchResult]:
        """Search for relevant clauses.

        Args:
            query: Natural language search query
            top_k: Number of results to return
            clause_type: Filter by clause type
            contract_ids: Filter to specific contracts
            score_threshold: Minimum relevance score
            use_hybrid: Use hybrid dense+sparse search
            session: DB session for enrichment

        Returns:
            List of SearchResult
        """
        # Check cache (graceful if Redis unavailable)
        cache_key = f"search:{hash(query)}:{top_k}:{clause_type}:{contract_ids}"
        try:
            cached = await redis_client.get_json(cache_key)
            if cached:
                logger.debug("search_cache_hit", query=query[:50])
                return [SearchResult(**r) for r in cached]
        except Exception:
            logger.debug("redis_cache_unavailable")

        # Check if Qdrant is available — fall back to SQL search if not
        qdrant_available = False
        try:
            qdrant_available = vector_client.health_check()
        except Exception:
            pass

        if not qdrant_available:
            logger.info("qdrant_unavailable_falling_back_to_sql_search")
            return await self._sql_text_search(
                query=query,
                top_k=top_k,
                clause_type=clause_type,
                contract_ids=contract_ids,
                session=session,
            )

        # Generate query embedding
        start = time.monotonic()
        try:
            query_embedding = embedding_service.embed_text(query)
        except Exception as e:
            logger.error("embedding_generation_failed", error=str(e))
            # Fall back to SQL search if embedding fails too
            logger.info("embedding_failed_falling_back_to_sql_search")
            return await self._sql_text_search(
                query=query,
                top_k=top_k,
                clause_type=clause_type,
                contract_ids=contract_ids,
                session=session,
            )

        # Qdrant is available — proceed with vector search
        if use_hybrid:
            results = self._hybrid_search(
                query, query_embedding, top_k * 2, contract_ids, clause_type
            )
        else:
            results = self._dense_search(
                query_embedding, top_k * 2, score_threshold, contract_ids, clause_type
            )

        # Apply MMR for diversity
        results = self._apply_mmr(results, query_embedding, top_k, lambda_param=0.7)

        # Filter by score threshold (only for dense-only search, RRF scores are rank-based)
        if not use_hybrid:
            results = [r for r in results if r["score"] >= score_threshold]

        # Enrich with DB data
        search_results = await self._enrich_results(results[:top_k], session)

        duration_ms = (time.monotonic() - start) * 1000
        logger.info(
            "search_complete",
            query=query[:50],
            results=len(search_results),
            duration_ms=round(duration_ms, 1),
        )

        # Cache results — use configured TTL (default 3600s / 1hr)
        try:
            await redis_client.set_json(
                cache_key,
                [r.model_dump() for r in search_results],
                ttl=settings.retrieval_cache_ttl,
            )
        except Exception:
            pass

        return search_results

    def _dense_search(
        self,
        query_embedding: list[float],
        top_k: int,
        score_threshold: float,
        contract_ids: list[str] | None,
        clause_type: str | None,
    ) -> list[dict]:
        """Dense-only vector search."""
        results = vector_client.search_dense(
            query_vector=query_embedding,
            top_k=top_k,
            score_threshold=score_threshold,
            contract_ids=contract_ids,
            clause_type=clause_type,
        )
        return [
            {
                "id": str(r.id),
                "score": r.score,
                "payload": r.payload,
                "vector": r.vector.get("dense") if r.vector else None,
            }
            for r in results
        ]

    def _hybrid_search(
        self,
        query: str,
        query_embedding: list[float],
        top_k: int,
        contract_ids: list[str] | None,
        clause_type: str | None,
    ) -> list[dict]:
        """Hybrid dense + sparse search with RRF fusion."""
        # Generate sparse vector for query
        sparse_vector = embedding_service.generate_sparse_vector(query)

        # Execute both searches in one round-trip
        dense_results, sparse_results = vector_client.search_hybrid(
            dense_vector=query_embedding,
            sparse_vector=sparse_vector,
            top_k=top_k,
            contract_ids=contract_ids,
            clause_type=clause_type,
        )

        # Reciprocal Rank Fusion
        return self._rrf_fusion(dense_results, sparse_results, k=60)

    def _rrf_fusion(
        self,
        dense_results: list,
        sparse_results: list,
        k: int = 60,
    ) -> list[dict]:
        """Reciprocal Rank Fusion to combine dense and sparse results.

        RRF score = sum(1 / (k + rank_i))
        """
        scores: dict[str, float] = {}
        payloads: dict[str, dict] = {}
        vectors: dict[str, list | None] = {}

        dense_weight = settings.dense_weight
        sparse_weight = settings.sparse_weight

        for rank, result in enumerate(dense_results, 1):
            rid = str(result.id)
            scores[rid] = scores.get(rid, 0) + dense_weight / (k + rank)
            payloads[rid] = result.payload
            vectors[rid] = result.vector.get("dense") if result.vector else None

        for rank, result in enumerate(sparse_results, 1):
            rid = str(result.id)
            scores[rid] = scores.get(rid, 0) + sparse_weight / (k + rank)
            if rid not in payloads:
                payloads[rid] = result.payload
                vectors[rid] = None

        # Sort by fused score
        sorted_ids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)

        # Normalize scores to 0-1 range for display
        if sorted_ids:
            max_score = scores[sorted_ids[0]]
            min_score = scores[sorted_ids[-1]]
            score_range = max_score - min_score if max_score > min_score else 1.0
        else:
            min_score = 0.0
            score_range = 1.0

        return [
            {
                "id": rid,
                "score": round(0.5 + 0.5 * (scores[rid] - min_score) / score_range, 4)
                if len(sorted_ids) > 1
                else 0.95,
                "payload": payloads[rid],
                "vector": vectors.get(rid),
            }
            for rid in sorted_ids
        ]

    def _apply_mmr(
        self,
        results: list[dict],
        query_embedding: list[float],
        top_k: int,
        lambda_param: float = 0.7,
    ) -> list[dict]:
        """Maximal Marginal Relevance for result diversity.

        Balances relevance and diversity.
        """
        if len(results) <= top_k:
            return results

        import numpy as np

        query_vec = np.array(query_embedding)
        selected = []
        candidates = list(results)

        while len(selected) < top_k and candidates:
            best_idx = 0
            best_score = -float("inf")

            for i, candidate in enumerate(candidates):
                # Relevance to query
                relevance = candidate["score"]

                # Max similarity to already selected
                max_sim = 0.0
                if selected and candidate.get("vector"):
                    cand_vec = np.array(candidate["vector"])
                    for sel in selected:
                        if sel.get("vector"):
                            sel_vec = np.array(sel["vector"])
                            sim = float(
                                np.dot(cand_vec, sel_vec)
                                / (np.linalg.norm(cand_vec) * np.linalg.norm(sel_vec) + 1e-8)
                            )
                            max_sim = max(max_sim, sim)

                mmr_score = lambda_param * relevance - (1 - lambda_param) * max_sim

                if mmr_score > best_score:
                    best_score = mmr_score
                    best_idx = i

            selected.append(candidates.pop(best_idx))

        return selected

    async def _enrich_results(
        self,
        results: list[dict],
        session: AsyncSession | None,
    ) -> list[SearchResult]:
        """Enrich vector search results with DB data."""
        search_results = []

        for r in results:
            payload = r.get("payload", {})

            # Get contract filename from DB if available
            contract_filename = "Unknown"
            if session and payload.get("contract_id"):
                result = await session.execute(
                    select(Contract.filename).where(
                        Contract.id == payload["contract_id"]
                    )
                )
                fname = result.scalar()
                if fname:
                    contract_filename = fname

            search_results.append(
                SearchResult(
                    clause_id=payload.get("clause_id", r["id"]),
                    contract_id=payload.get("contract_id", ""),
                    contract_filename=contract_filename,
                    clause_type=payload.get("clause_type", "unknown"),
                    clause_label=payload.get("clause_label", ""),
                    text=payload.get("text_preview", ""),
                    score=round(r["score"], 4),
                    highlights=[],
                )
            )

        return search_results

    async def find_similar(
        self,
        clause_id: str,
        top_k: int = 5,
        score_threshold: float = 0.6,
        exclude_same_contract: bool = True,
        session: AsyncSession | None = None,
    ) -> list[SearchResult]:
        """Find clauses similar to a given clause."""
        # Try Qdrant first
        qdrant_available = False
        try:
            qdrant_available = vector_client.health_check()
        except Exception:
            pass

        if qdrant_available:
            # Get the clause's embedding from Qdrant
            point = vector_client.get_point(clause_id)
            if not point:
                return []

            clause_vector = point.vector.get("dense") if point.vector else None
            if not clause_vector:
                return []

            contract_id = point.payload.get("contract_id") if point.payload else None

            # Search with the clause's vector
            results = vector_client.search_dense(
                query_vector=clause_vector,
                top_k=top_k + 5,
                score_threshold=score_threshold,
            )

            # Filter and convert
            filtered = []
            for r in results:
                rid = str(r.id)
                if rid == clause_id:
                    continue
                if exclude_same_contract and r.payload.get("contract_id") == contract_id:
                    continue
                filtered.append(
                    {
                        "id": rid,
                        "score": r.score,
                        "payload": r.payload,
                        "vector": None,
                    }
                )

            return await self._enrich_results(filtered[:top_k], session)

        # Fallback: SQL-based similarity (same clause_type from different contracts)
        if not session:
            return []

        # Get the source clause
        source = await session.get(Clause, clause_id)
        if not source:
            return []

        stmt = (
            select(
                Clause.id,
                Clause.contract_id,
                Clause.clause_type,
                Clause.clause_label,
                Clause.text,
                Clause.section_number,
                Clause.page_number,
                Contract.filename,
            )
            .join(Contract, Clause.contract_id == Contract.id)
            .where(Clause.id != clause_id)
            .where(Clause.clause_type == source.clause_type)
        )

        if exclude_same_contract:
            stmt = stmt.where(Clause.contract_id != source.contract_id)

        stmt = stmt.limit(top_k)
        result = await session.execute(stmt)
        rows = result.all()

        return [
            SearchResult(
                clause_id=str(row.id),
                contract_id=str(row.contract_id),
                contract_filename=row.filename or "Unknown",
                clause_type=row.clause_type or "unknown",
                clause_label=row.clause_label or "",
                text=row.text or "",
                score=round(max(0.6, 1.0 - (i * 0.05)), 4),
                section_number=row.section_number,
                page_number=row.page_number,
                highlights=[],
            )
            for i, row in enumerate(rows)
        ]


# Singleton
retrieval_service = RetrievalService()
