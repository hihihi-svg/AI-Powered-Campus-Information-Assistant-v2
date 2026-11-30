"""Embedding generator supporting CPU ONNX inference (fastembed), caching, retries, and dimension checks."""
from __future__ import annotations

import os
import time
from typing import Any, Iterable
from src.common import ROOT, load_yaml, get_logger
from src.embeddings.cache import EmbeddingCache

log = get_logger("embedder")

def get_embedding_config() -> dict:
    return load_yaml("config/embedding_config.yaml")

class EmbeddingEngine:
    def __init__(self, model_name: str | None = None, cache: EmbeddingCache | None = None):
        cfg = get_embedding_config()["embedding"]
        self.model_name = model_name or cfg["selected_model"]
        self.batch_size = cfg.get("batch_size", 64)
        self.max_retries = cfg.get("max_retries", 3)
        self.cache = cache or EmbeddingCache()
        self.expected_dim = 384 if "small" in self.model_name or "MiniLM" in self.model_name else 768
        self._model = None

    def _load_model(self):
        if self._model is None:
            from fastembed import TextEmbedding
            threads = int(os.getenv("FASTEMBED_THREADS", "2"))
            log.info("Loading fastembed model: %s (threads=%d)", self.model_name, threads)
            self._model = TextEmbedding(model_name=self.model_name, threads=threads)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of raw texts with retries and dimension validation."""
        self._load_model()
        if not texts:
            return []

        last_err = None
        for attempt in range(1, self.max_retries + 1):
            try:
                raw_embeds = list(self._model.embed(texts, batch_size=self.batch_size))
                vectors = [v.tolist() if hasattr(v, "tolist") else list(v) for v in raw_embeds]
                # Validate dimensions
                for v in vectors:
                    if len(v) != self.expected_dim:
                        raise ValueError(f"Vector dimension mismatch: expected {self.expected_dim}, got {len(v)}")
                return vectors
            except Exception as e:
                last_err = e
                log.warning("Embedding attempt %d failed: %r", attempt, e)
                time.sleep(1.0 * attempt)

        raise RuntimeError(f"Failed to embed batch after {self.max_retries} attempts: {last_err}")

    def embed_text(self, text: str) -> list[float]:
        """Embed a single query or text string with SQLite cache lookup."""
        if not text:
            raise ValueError("Failed to generate embedding for empty text")

        from src.common import sha256_text
        c_hash = sha256_text(text)
        cached = self.cache.get(c_hash)
        if cached is not None and len(cached) == self.expected_dim:
            return cached

        vectors = self.embed_texts([text])
        if not vectors:
            raise ValueError("Failed to generate embedding for empty text")

        vec = vectors[0]
        try:
            self.cache.put_many([(c_hash, vec, self.model_name)])
        except Exception as e:
            log.warning("Failed to cache query embedding: %s", e)
        return vec


        raise RuntimeError(f"Failed to embed batch after {self.max_retries} attempts: {last_err}")

    def embed_chunks(
        self,
        chunks: list[dict[str, Any]],
        on_progress: Any = None
    ) -> tuple[dict[str, list[float]], dict[str, Any]]:
        """Embeds a collection of chunks using hash-based caching and batching.
        Returns (chunk_id_to_vector_map, stats).
        """
        # Step 1: Identify unique content hashes
        unique_hashes = {}
        for c in chunks:
            h = c["content_hash"]
            if h not in unique_hashes:
                unique_hashes[h] = c["content"]

        total_unique = len(unique_hashes)
        
        # Step 2: Query cache for existing embeddings
        cached_vectors = self.cache.get_many(unique_hashes.keys())
        cache_hits = len(cached_vectors)
        missing_hashes = [h for h in unique_hashes if h not in cached_vectors]

        log.info("Total unique chunk hashes: %d (Cache hits: %d, Missing: %d)",
                 total_unique, cache_hits, len(missing_hashes))

        # Step 3: Compute missing embeddings in batches
        newly_computed = 0
        if missing_hashes:
            texts_to_embed = [unique_hashes[h] for h in missing_hashes]
            bs = self.batch_size
            
            for i in range(0, len(missing_hashes), bs):
                batch_hashes = missing_hashes[i:i+bs]
                batch_texts = texts_to_embed[i:i+bs]
                batch_vectors = self.embed_texts(batch_texts)

                # Cache newly computed embeddings
                to_cache = [
                    (h, vec, self.model_name)
                    for h, vec in zip(batch_hashes, batch_vectors)
                ]
                self.cache.put_many(to_cache)

                for h, vec in zip(batch_hashes, batch_vectors):
                    cached_vectors[h] = vec
                
                newly_computed += len(batch_hashes)
                if on_progress:
                    on_progress(newly_computed, len(missing_hashes))

        # Step 4: Map vectors to chunk_ids
        chunk_vectors = {}
        for c in chunks:
            h = c["content_hash"]
            if h in cached_vectors:
                chunk_vectors[c["chunk_id"]] = cached_vectors[h]

        stats = {
            "model_name": self.model_name,
            "dimension": self.expected_dim,
            "total_chunks_requested": len(chunks),
            "unique_content_hashes": total_unique,
            "cache_hits": cache_hits,
            "newly_computed": newly_computed,
            "total_mapped_vectors": len(chunk_vectors),
            "cache_hit_rate_pct": round(cache_hits / max(total_unique, 1) * 100, 1)
        }

        return chunk_vectors, stats
