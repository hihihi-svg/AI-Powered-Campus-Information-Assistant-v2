"""Local embedded Qdrant vector database manager:
- Pure local disk persistence without requiring a server daemon
- Strict metadata payload preservation and indexing
- Deterministic point UUIDs (UUIDv5) for exact chunk traceability
- Incremental upserts and query interface
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any
from src.common import ROOT, load_yaml, get_logger

log = get_logger("vector_store")

def get_vector_config() -> dict:
    return load_yaml("config/embedding_config.yaml")["vector_store"]

def deterministic_uuid(chunk_id: str) -> str:
    """Generates a stable deterministic UUIDv5 from chunk_id for idempotent vector storage."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"rvce_kb_{chunk_id}"))

class QdrantVectorStore:
    def __init__(self, db_path: Path | str | None = None, collection_name: str | None = None):
        from qdrant_client import QdrantClient
        from qdrant_client.models import Distance, VectorParams, PayloadSchemaType

        cfg = get_vector_config()
        self.db_path = Path(db_path or (ROOT / cfg["path"]))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name or cfg["collection_name"]
        self.dim = cfg.get("dimension", 384)
        self.batch_size = cfg.get("batch_upsert_size", 250)

        self.client = QdrantClient(path=str(self.db_path))
        self._init_collection()

    def _init_collection(self):
        from qdrant_client.models import Distance, VectorParams, PayloadSchemaType

        collections = [c.name for c in self.client.get_collections().collections]
        if self.collection_name not in collections:
            log.info("Creating Qdrant collection: %s (dim=%d, distance=Cosine)", self.collection_name, self.dim)
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=self.dim, distance=Distance.COSINE)
            )

            # Create payload indexes for fast retrieval filtering
            indexed_fields = [
                ("source_type", PayloadSchemaType.KEYWORD),
                ("category", PayloadSchemaType.KEYWORD),
                ("department", PayloadSchemaType.KEYWORD),
                ("placement_year", PayloadSchemaType.INTEGER),
                ("academic_year", PayloadSchemaType.KEYWORD),
                ("email_thread_id", PayloadSchemaType.KEYWORD),
                ("document_id", PayloadSchemaType.KEYWORD)
            ]
            for field, schema in indexed_fields:
                try:
                    self.client.create_payload_index(
                        collection_name=self.collection_name,
                        field_name=field,
                        field_schema=schema
                    )
                except Exception as e:
                    log.warning("Index on %s already exists or failed: %r", field, e)

    def upsert_chunks(
        self,
        chunks: list[dict[str, Any]],
        vectors_map: dict[str, list[float]],
        on_progress: Any = None
    ) -> dict[str, Any]:
        from qdrant_client.models import PointStruct

        points = []
        for chk in chunks:
            cid = chk["chunk_id"]
            if cid not in vectors_map:
                continue
            vec = vectors_map[cid]
            p_id = deterministic_uuid(cid)
            
            payload = {
                "chunk_id": cid,
                "document_id": chk["document_id"],
                "source_id": chk["source_id"],
                "source_type": chk["source_type"],
                "source_url": chk.get("source_url"),
                "title": chk.get("title"),
                "category": chk.get("category"),
                "academic_year": chk.get("academic_year"),
                "placement_year": chk.get("placement_year"),
                "department": chk.get("department"),
                "page_number": chk.get("page_number"),
                "email_thread_id": chk.get("email_thread_id"),
                "parent_document_id": chk.get("parent_document_id"),
                "related_document_ids": chk.get("related_document_ids", []),
                "chunk_index": chk.get("chunk_index"),
                "total_chunks": chk.get("total_chunks"),
                "content": chk.get("content"),
                "content_hash": chk.get("content_hash"),
                "token_count": chk.get("token_count")
            }
            points.append(PointStruct(id=p_id, vector=vec, payload=payload))

        total_points = len(points)
        upserted = 0
        for i in range(0, total_points, self.batch_size):
            batch = points[i:i+self.batch_size]
            self.client.upsert(collection_name=self.collection_name, points=batch)
            upserted += len(batch)
            if on_progress:
                on_progress(upserted, total_points)

        col_info = self.client.get_collection(self.collection_name)
        return {
            "collection_name": self.collection_name,
            "total_points_in_collection": col_info.points_count,
            "points_upserted_in_run": upserted,
            "status": col_info.status.value if hasattr(col_info.status, "value") else str(col_info.status),
        }


    def count(self) -> int:
        return self.client.get_collection(self.collection_name).points_count

    def search(
        self,
        query_vector: list[float],
        limit: int = 10,
        source_type: str | None = None,
        department: str | None = None,
        placement_year: int | None = None
    ) -> list[dict[str, Any]]:
        """Dense similarity search over points with optional metadata filtering."""
        from qdrant_client.models import Filter, FieldCondition, MatchValue

        conditions = []
        if source_type:
            conditions.append(FieldCondition(key="source_type", match=MatchValue(value=source_type)))
        if department:
            conditions.append(FieldCondition(key="department", match=MatchValue(value=department)))
        if placement_year:
            conditions.append(FieldCondition(key="placement_year", match=MatchValue(value=placement_year)))

        query_filter = Filter(must=conditions) if conditions else None

        res = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=query_filter,
            limit=limit,
            with_payload=True
        )

        return [
            {
                "id": str(p.id),
                "score": float(p.score),
                "payload": p.payload or {}
            }
            for p in res.points
        ]


    def close(self):
        try:
            self.client.close()
        except Exception:
            pass

