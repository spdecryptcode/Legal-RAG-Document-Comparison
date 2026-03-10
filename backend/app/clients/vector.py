"""Qdrant vector database client."""

import structlog
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    HnswConfigDiff,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    SearchParams,
    SparseIndexParams,
    SparseVector,
    SparseVectorParams,
    VectorParams,
)

from app.config import settings

logger = structlog.get_logger(__name__)


class VectorClient:
    """Qdrant vector database client for clause embeddings."""

    def __init__(self) -> None:
        self._client = QdrantClient(
            host=settings.qdrant_host,
            port=settings.qdrant_port,
            grpc_port=settings.qdrant_grpc_port,
            prefer_grpc=True,
            timeout=30,
        )
        self._collection = settings.qdrant_collection

    async def ensure_collection(self) -> None:
        """Create the collection if it doesn't exist, with HNSW + sparse config."""
        try:
            self._client.get_collection(self._collection)
            logger.info("qdrant_collection_exists", collection=self._collection)
        except (UnexpectedResponse, Exception):
            self._client.create_collection(
                collection_name=self._collection,
                vectors_config={
                    "dense": VectorParams(
                        size=settings.qdrant_vector_size,
                        distance=Distance.COSINE,
                        hnsw_config=HnswConfigDiff(
                            m=16,
                            ef_construct=200,
                        ),
                    ),
                },
                sparse_vectors_config={
                    "sparse": SparseVectorParams(
                        index=SparseIndexParams(on_disk=False),
                    ),
                },
            )
            # Create payload indexes for filtering
            for field, schema_type in [
                ("contract_id", PayloadSchemaType.KEYWORD),
                ("clause_type", PayloadSchemaType.KEYWORD),
                ("clause_id", PayloadSchemaType.KEYWORD),
            ]:
                self._client.create_payload_index(
                    collection_name=self._collection,
                    field_name=field,
                    field_schema=schema_type,
                )
            logger.info("qdrant_collection_created", collection=self._collection)

    def upsert_points(
        self,
        points: list[PointStruct],
        batch_size: int = 100,
    ) -> None:
        """Upsert embedding points into the collection."""
        for i in range(0, len(points), batch_size):
            batch = points[i : i + batch_size]
            self._client.upsert(
                collection_name=self._collection,
                points=batch,
            )
        logger.info("points_upserted", count=len(points))

    def search_dense(
        self,
        query_vector: list[float],
        top_k: int = 10,
        score_threshold: float | None = None,
        contract_ids: list[str] | None = None,
        clause_type: str | None = None,
    ) -> list:
        """Dense vector search with optional filters."""
        must_conditions = []
        if contract_ids:
            for cid in contract_ids:
                must_conditions.append(
                    FieldCondition(key="contract_id", match=MatchValue(value=cid))
                )
        if clause_type:
            must_conditions.append(
                FieldCondition(key="clause_type", match=MatchValue(value=clause_type))
            )

        query_filter = Filter(must=must_conditions) if must_conditions else None

        response = self._client.query_points(
            collection_name=self._collection,
            query=query_vector,
            using="dense",
            query_filter=query_filter,
            limit=top_k,
            score_threshold=score_threshold,
            search_params=SearchParams(hnsw_ef=128, exact=False),
            with_payload=True,
            with_vectors=True,
        )
        return response.points

    def search_hybrid(
        self,
        dense_vector: list[float],
        sparse_vector: SparseVector,
        top_k: int = 10,
        contract_ids: list[str] | None = None,
        clause_type: str | None = None,
    ) -> tuple[list, list]:
        """Hybrid search with both dense and sparse vectors."""
        must_conditions = []
        if contract_ids:
            for cid in contract_ids:
                must_conditions.append(
                    FieldCondition(key="contract_id", match=MatchValue(value=cid))
                )
        if clause_type:
            must_conditions.append(
                FieldCondition(key="clause_type", match=MatchValue(value=clause_type))
            )

        query_filter = Filter(must=must_conditions) if must_conditions else None

        # Dense search
        dense_response = self._client.query_points(
            collection_name=self._collection,
            query=dense_vector,
            using="dense",
            query_filter=query_filter,
            limit=top_k,
            search_params=SearchParams(hnsw_ef=128),
            with_payload=True,
            with_vectors=True,
        )

        # Sparse search
        sparse_response = self._client.query_points(
            collection_name=self._collection,
            query=sparse_vector,
            using="sparse",
            query_filter=query_filter,
            limit=top_k,
            with_payload=True,
        )

        return dense_response.points, sparse_response.points

    def delete_by_contract(self, contract_id: str) -> None:
        """Delete all points belonging to a contract."""
        self._client.delete(
            collection_name=self._collection,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="contract_id", match=MatchValue(value=contract_id)
                    )
                ]
            ),
        )
        logger.info("points_deleted_for_contract", contract_id=contract_id)

    def get_point(self, point_id: str) -> dict | None:
        """Retrieve a specific point by ID."""
        try:
            results = self._client.retrieve(
                collection_name=self._collection,
                ids=[point_id],
                with_vectors=True,
                with_payload=True,
            )
            return results[0] if results else None
        except Exception:
            return None

    def get_points_batch(self, point_ids: list[str]) -> list:
        """Retrieve multiple points by IDs.

        Returns list of Record objects (with .id, .vector, .payload).
        Missing IDs are silently skipped.
        """
        if not point_ids:
            return []
        try:
            results = self._client.retrieve(
                collection_name=self._collection,
                ids=point_ids,
                with_vectors=True,
                with_payload=True,
            )
            return results
        except Exception as e:
            logger.error("get_points_batch_failed", error=str(e), count=len(point_ids))
            return []

    def health_check(self) -> bool:
        """Check if Qdrant is reachable."""
        try:
            self._client.get_collections()
            return True
        except Exception as e:
            logger.error("qdrant_health_check_failed", error=str(e))
            return False

    def collection_info(self) -> dict:
        """Get collection statistics."""
        try:
            info = self._client.get_collection(self._collection)
            return {
                "points_count": info.points_count,
                "vectors_count": info.vectors_count,
                "status": info.status.value,
            }
        except Exception:
            return {"error": "Collection not found"}


# Singleton instance
vector_client = VectorClient()
