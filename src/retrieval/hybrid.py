"""Hybrid retrieval engine for RVCE Campus Intelligence Assistant.

Combines:
1. Dense semantic vector retrieval (Qdrant + FastEmbed BGE-small-en-v1.5)
2. Sparse BM25 lexical keyword retrieval (Rank-BM25 over chunk tokens)
3. Exact entity matching (Department codes, company names, course codes, circular dates)
4. Context & Relationship expansion (Email threads via document_relationships.json, parent-child docs)
5. Reciprocal Rank Fusion (RRF) for robust multi-signal score merging.
"""
from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from pathlib import Path
import time
from typing import Any, Callable

from src.common import ROOT, read_json, read_jsonl
from src.embeddings.embedder import EmbeddingEngine
from src.embeddings.vector_store import QdrantVectorStore


def tokenize_for_bm25(text: str) -> list[str]:
    """Simple alphanumeric tokenizer with lowercase normalization for BM25."""
    clean = re.sub(r"[^a-zA-Z0-9\s]", " ", text)
    return [t.lower() for t in clean.split() if len(t) >= 2]



class BM25Retriever:
    """In-memory BM25 index over campus chunks."""

    def __init__(self, chunks: list[dict[str, Any]] | None = None, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.chunks: list[dict[str, Any]] = []
        self.chunk_by_id: dict[str, dict[str, Any]] = {}
        self.corpus_size = 0
        self.avg_doc_len = 0.0
        self.doc_lens: list[int] = []
        self.doc_freqs: dict[str, int] = defaultdict(int)
        self.term_freqs: list[dict[str, int]] = []
        self.inverted_index: dict[str, list[tuple[int, int]]] = defaultdict(list)

        if chunks:
            self.index(chunks)

    def index(self, chunks: list[dict[str, Any]]) -> None:
        self.chunks = chunks
        self.chunk_by_id = {c["chunk_id"]: c for c in chunks}
        self.corpus_size = len(chunks)
        self.doc_lens = []
        self.doc_freqs = defaultdict(int)
        self.term_freqs = []
        self.inverted_index = defaultdict(list)

        total_tokens = 0
        for i, chunk in enumerate(chunks):
            # Chunk records store their body under "content" (older fixtures used "text").
            # Indexing only chunk["text"] silently reduced BM25 to title-only matching.
            text = f"{chunk.get('title', '')} {chunk.get('content') or chunk.get('text') or ''}"
            tokens = tokenize_for_bm25(text)
            doc_len = len(tokens)
            self.doc_lens.append(doc_len)
            total_tokens += doc_len

            tf: dict[str, int] = defaultdict(int)
            for t in tokens:
                tf[t] += 1
            self.term_freqs.append(tf)

            for t, count in tf.items():
                self.doc_freqs[t] += 1
                self.inverted_index[t].append((i, count))

        self.avg_doc_len = (total_tokens / self.corpus_size) if self.corpus_size > 0 else 0.0

    def query(
        self,
        query_str: str,
        top_k: int = 20,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        tokens = tokenize_for_bm25(query_str)
        if not tokens or self.corpus_size == 0:
            return []

        scores: dict[int, float] = defaultdict(float)

        for token in tokens:
            df = self.doc_freqs.get(token, 0)
            if df == 0:
                continue
            # Standard Lucene/BM25 IDF
            idf = math.log(1.0 + (self.corpus_size - df + 0.5) / (df + 0.5))

            for i, tf in self.inverted_index.get(token, []):
                doc_len = self.doc_lens[i]
                denom = tf + self.k1 * (1.0 - self.b + self.b * (doc_len / (self.avg_doc_len or 1.0)))
                score = idf * (tf * (self.k1 + 1.0)) / denom
                scores[i] += score

        # Apply optional metadata filtering
        results = []
        for i, score in scores.items():
            if score <= 0.0:
                continue
            chunk = self.chunks[i]
            if filters:
                match = True
                for k, v in filters.items():
                    if chunk.get(k) != v and chunk.get("metadata", {}).get(k) != v:
                        match = False
                        break
                if not match:
                    continue

            results.append({
                "chunk_id": chunk["chunk_id"],
                "score": float(score),
                "method": "sparse_bm25",
                "chunk": chunk,
            })

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]


class ExactEntityMatcher:
    """Exact entity matching for RVCE department codes, company names, course codes, and years."""

    KNOWN_DEPARTMENTS = [
        "CSE", "ISE", "ECE", "EEE", "MECH", "CIVIL", "CHEM", "BIOTECH",
        "AIML", "AIDS", "CYBER", "MCA", "MBA", "PHYSICS", "MATHEMATICS", "AEROSPACE"
    ]

    def __init__(self, chunks: list[dict[str, Any]] | None = None):
        self.chunks = chunks or []
        self._normalized_texts: list[str] = [
            f"{c.get('title', '')} {c.get('content') or c.get('text') or ''}".upper()
            for c in self.chunks
        ]

    def match(
        self,
        query_str: str,
        top_k: int = 15,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        tokens = tokenize_for_bm25(query_str)
        q_upper = query_str.upper()
        
        detected_entities = []
        for dept in self.KNOWN_DEPARTMENTS:
            if re.search(r"\b" + re.escape(dept) + r"\b", q_upper):
                detected_entities.append(("department", dept))

        # Check for year patterns (e.g. 2024, 2025, 2026, 2027)
        years = re.findall(r"\b(202[0-9])\b", query_str)
        for y in years:
            detected_entities.append(("year", int(y)))

        if not detected_entities:
            return []

        results = []
        for i, chunk in enumerate(self.chunks):
            if filters:
                match = True
                for k, v in filters.items():
                    if chunk.get(k) != v and chunk.get("metadata", {}).get(k) != v:
                        match = False
                        break
                if not match:
                    continue

            text_upper = self._normalized_texts[i]
            score = 0.0
            for ent_type, val in detected_entities:
                if ent_type == "department":
                    if chunk.get("department") == val:
                        score += 5.0
                    elif str(val) in text_upper:
                        score += 2.0
                elif ent_type == "year":
                    if chunk.get("placement_year") == val or chunk.get("academic_year") == val:
                        score += 4.0
                    elif str(val) in text_upper:
                        score += 1.5

            if score > 0:
                results.append({
                    "chunk_id": chunk["chunk_id"],
                    "score": score,
                    "method": "exact_entity",
                    "chunk": chunk,
                })

        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]


def reciprocal_rank_fusion(
    ranked_lists: list[list[dict[str, Any]]],
    weights: list[float] | None = None,
    k_const: int = 60,
) -> list[dict[str, Any]]:
    """Combines multiple ranked lists using Reciprocal Rank Fusion (RRF).
    
    RRF Score = SUM_m [ weight_m / (k_const + rank_m(item)) ]
    """
    if not ranked_lists:
        return []
    if weights is None:
        weights = [1.0] * len(ranked_lists)

    scores: dict[str, float] = defaultdict(float)
    chunk_store: dict[str, dict[str, Any]] = {}
    methods_matched: dict[str, set[str]] = defaultdict(set)

    for list_idx, ranked_list in enumerate(ranked_lists):
        w = weights[list_idx]
        for rank, item in enumerate(ranked_list, start=1):
            cid = item["chunk_id"]
            scores[cid] += w / (k_const + rank)
            if "chunk" in item and item["chunk"]:
                chunk_store[cid] = item["chunk"]
            methods_matched[cid].add(item.get("method", f"rank_list_{list_idx}"))

    fused = []
    for cid, score in scores.items():
        fused.append({
            "chunk_id": cid,
            "score": round(score, 6),
            "matched_methods": sorted(list(methods_matched[cid])),
            "chunk": chunk_store.get(cid, {}),
        })

    fused.sort(key=lambda x: x["score"], reverse=True)
    return fused


class HybridRetriever:
    """Unified hybrid retrieval orchestrator combining dense semantic search,

    sparse BM25 search, exact entity matching, and relationship expansion.
    """

    def __init__(
        self,
        embedder: EmbeddingEngine | None = None,
        vector_store: QdrantVectorStore | None = None,
        chunks_path: Path | str | None = None,
        relationships_path: Path | str | None = None,
    ):
        self.embedder = embedder or EmbeddingEngine()
        self.vector_store = vector_store or QdrantVectorStore()

        chunks_file = Path(chunks_path or (ROOT / "data" / "chunks" / "campus_chunks.jsonl"))
        self.chunks = list(read_jsonl(chunks_file)) if chunks_file.exists() else []
        self.chunk_by_id = {c["chunk_id"]: c for c in self.chunks}
        self.chunks_by_doc_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for c in self.chunks:
            doc_id = c.get("document_id")
            if doc_id:
                self.chunks_by_doc_id[doc_id].append(c)

        rel_file = Path(relationships_path or (ROOT / "data" / "context" / "document_relationships.json"))
        self.relationships = read_json(rel_file) if rel_file.exists() else {}

        # Initialize sub-retrievers
        self.bm25 = BM25Retriever(self.chunks)
        self.exact_matcher = ExactEntityMatcher(self.chunks)

    def retrieve(
        self,
        query: str,
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
        dense_weight: float = 1.0,
        bm25_weight: float = 1.0,
        entity_weight: float = 0.5,
        expand_threads: bool = True,
        thread_expansion_limit: int = 2,
        tracer: Any = None,
    ) -> list[dict[str, Any]]:
        """Run hybrid multi-stage retrieval and return top_k reranked and expanded results."""
        if not query or not query.strip():
            return []

        # 1. Dense Semantic Retrieval
        dense_results = []
        t0_dense = time.time()
        dense_success = True
        dense_err = None
        emb_done = False
        try:
            # Trace embedding step
            t0_emb = time.time()
            from src.common import sha256_text
            c_hash = sha256_text(query)
            cached_vec = self.embedder.cache.get(c_hash)
            cache_hit = cached_vec is not None and len(cached_vec) == self.embedder.expected_dim
            q_vec = self.embedder.embed_text(query)
            emb_done = True
            t_emb = time.time() - t0_emb
            if tracer:
                tracer.trace_embedding(
                    model_name=self.embedder.model_name,
                    dim=len(q_vec),
                    duration=t_emb,
                    cache_hit=cache_hit,
                    success=True,
                    start_time=t0_emb,
                )

            t0_qdrant = time.time()
            q_hits = self.vector_store.search(
                query_vector=q_vec,
                limit=top_k * 2,
                source_type=filters.get("source_type") if filters else None,
                department=filters.get("department") if filters else None,
                placement_year=filters.get("placement_year") if filters else None,
            )
            for hit in q_hits:
                cid = hit["payload"]["chunk_id"]
                dense_results.append({
                    "chunk_id": cid,
                    "score": hit["score"],
                    "method": "dense_semantic",
                    "chunk": self.chunk_by_id.get(cid, hit["payload"]),
                })
        except Exception as e:
            dense_success = False
            dense_err = str(e)
            try:
                from src.monitoring.metrics import RAG_PIPELINE_ERRORS_TOTAL, RAG_RETRIEVAL_ERRORS_TOTAL
                stage_label = "qdrant_dense" if emb_done else "embedding"
                err_label = "qdrant_error" if emb_done else "embedding_error"
                RAG_RETRIEVAL_ERRORS_TOTAL.labels(stage=stage_label).inc()
                RAG_PIPELINE_ERRORS_TOTAL.labels(stage="retrieval", error_type=err_label).inc()
            except Exception:
                pass
            print(f"[Warning] Dense retrieval failed: {e}")
        finally:
            t_dense = time.time() - t0_dense
            if tracer:
                scores = [r["score"] for r in dense_results] if dense_results else []
                tracer.trace_dense_retrieval(
                    collection_name=self.vector_store.collection_name,
                    top_k=top_k * 2,
                    duration=t_dense,
                    chunk_count=len(dense_results),
                    min_score=min(scores) if scores else None,
                    max_score=max(scores) if scores else None,
                    success=dense_success,
                    error=dense_err,
                    start_time=t0_dense,
                )

        # 2. Sparse Lexical BM25 Retrieval
        t0_bm25 = time.time()
        try:
            bm25_results = self.bm25.query(query, top_k=top_k * 2, filters=filters)
        except Exception:
            try:
                from src.monitoring.metrics import RAG_PIPELINE_ERRORS_TOTAL, RAG_RETRIEVAL_ERRORS_TOTAL
                RAG_RETRIEVAL_ERRORS_TOTAL.labels(stage="bm25").inc()
                RAG_PIPELINE_ERRORS_TOTAL.labels(stage="retrieval", error_type="bm25_error").inc()
            except Exception:
                pass
            raise
        t_bm25 = time.time() - t0_bm25
        if tracer:
            tracer.trace_bm25_retrieval(
                top_k=top_k * 2,
                duration=t_bm25,
                candidate_count=len(bm25_results),
                success=True,
                start_time=t0_bm25,
            )

        # 3. Exact Entity Matching
        t0_ent = time.time()
        entity_results = self.exact_matcher.match(query, top_k=top_k, filters=filters)
        t_ent = time.time() - t0_ent
        if tracer:
            q_upper = query.upper()
            actual_types = []
            if any(re.search(r"\b" + re.escape(d) + r"\b", q_upper) for d in self.exact_matcher.KNOWN_DEPARTMENTS):
                actual_types.append("department")
            if re.search(r"\b202[0-9]\b", query):
                actual_types.append("year")
            tracer.trace_exact_matching(
                duration=t_ent,
                matched_entity_count=len(entity_results),
                detected_types=actual_types,
                success=True,
                start_time=t0_ent,
            )

        # 4. Multi-signal Reciprocal Rank Fusion (RRF)
        t0_rrf = time.time()
        total_candidates_before = len(dense_results) + len(bm25_results) + len(entity_results)
        try:
            fused = reciprocal_rank_fusion(
                ranked_lists=[dense_results, bm25_results, entity_results],
                weights=[dense_weight, bm25_weight, entity_weight],
                k_const=60,
            )
        except Exception:
            try:
                from src.monitoring.metrics import RAG_PIPELINE_ERRORS_TOTAL, RAG_RETRIEVAL_ERRORS_TOTAL
                RAG_RETRIEVAL_ERRORS_TOTAL.labels(stage="rrf").inc()
                RAG_PIPELINE_ERRORS_TOTAL.labels(stage="retrieval", error_type="rrf_error").inc()
            except Exception:
                pass
            raise
        t_rrf = time.time() - t0_rrf
        if tracer:
            tracer.trace_rrf_fusion(
                duration=t_rrf,
                candidates_before=total_candidates_before,
                results_after=len(fused),
                k_const=60,
                weights=[dense_weight, bm25_weight, entity_weight],
                success=True,
                start_time=t0_rrf,
            )

        top_candidates = fused[:top_k]

        # 5. Relationship & Thread Expansion
        if expand_threads and self.relationships:
            top_candidates = self._expand_relationships(top_candidates, limit_per_doc=thread_expansion_limit)

        return top_candidates[:top_k]

    def _expand_relationships(
        self,
        candidates: list[dict[str, Any]],
        limit_per_doc: int = 2,
    ) -> list[dict[str, Any]]:
        """Expand email threads or document attachments for high-scoring chunks."""
        existing_cids = set(c["chunk_id"] for c in candidates)
        expanded = list(candidates)

        for c in candidates:
            chunk = c.get("chunk", {})
            doc_id = chunk.get("document_id")
            if not doc_id:
                continue

            rel = self.relationships.get(doc_id)
            if not rel:
                continue

            # Thread sibling expansion for emails
            thread_doc_ids = rel.get("thread_doc_ids", [])
            for tid in thread_doc_ids:
                if tid == doc_id:
                    continue
                # Add first chunk of thread sibling
                sibling_chunks = self.chunks_by_doc_id.get(tid, [])
                for candidate_chunk in sibling_chunks:
                    if candidate_chunk["chunk_id"] not in existing_cids:
                        existing_cids.add(candidate_chunk["chunk_id"])
                        expanded.append({
                            "chunk_id": candidate_chunk["chunk_id"],
                            "score": c["score"] * 0.7,  # discounted inherited score
                            "matched_methods": ["thread_expansion"],
                            "chunk": candidate_chunk,
                            "expanded_from": doc_id,
                        })
                        break

        # Re-sort after expansion
        expanded.sort(key=lambda x: x["score"], reverse=True)
        return expanded
