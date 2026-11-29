"""Persistent SQLite-backed embedding cache keyed by SHA-256 content_hash.
Avoids redundant embedding re-computations across runs.
"""
from __future__ import annotations

import sqlite3
import struct
from pathlib import Path
from typing import Iterable
from src.common import ROOT, utc_now

class EmbeddingCache:
    def __init__(self, db_path: Path | str | None = None):
        if db_path is None:
            db_path = ROOT / "data" / "embeddings" / "cache" / "embedding_cache.db"
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS chunk_embeddings (
                    content_hash TEXT PRIMARY KEY,
                    dimension INTEGER NOT NULL,
                    model_name TEXT NOT NULL,
                    vector_blob BLOB NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            conn.commit()

    @staticmethod
    def _pack_vector(vector: list[float]) -> bytes:
        return struct.pack(f"{len(vector)}f", *vector)

    @staticmethod
    def _unpack_vector(blob: bytes, dim: int) -> list[float]:
        return list(struct.unpack(f"{dim}f", blob))

    def get(self, content_hash: str) -> list[float] | None:
        with self._get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT vector_blob, dimension FROM chunk_embeddings WHERE content_hash = ?", (content_hash,))
            row = cur.fetchone()
            if row:
                return self._unpack_vector(row[0], row[1])
        return None

    def get_many(self, content_hashes: Iterable[str]) -> dict[str, list[float]]:
        results = {}
        h_list = list(content_hashes)
        if not h_list:
            return results
        
        # Batch in chunks of 500 parameters for SQLite parameter limit
        with self._get_connection() as conn:
            cur = conn.cursor()
            for i in range(0, len(h_list), 500):
                batch = h_list[i:i+500]
                placeholders = ",".join("?" for _ in batch)
                cur.execute(
                    f"SELECT content_hash, vector_blob, dimension FROM chunk_embeddings WHERE content_hash IN ({placeholders})",
                    batch
                )
                for h, blob, dim in cur.fetchall():
                    results[h] = self._unpack_vector(blob, dim)
        return results

    def put_many(self, items: list[tuple[str, list[float], str]]):
        """Inserts multiple (content_hash, vector, model_name) items."""
        if not items:
            return
        now = utc_now()
        rows = [
            (h, len(vec), model, self._pack_vector(vec), now)
            for h, vec, model in items
        ]
        with self._get_connection() as conn:
            conn.executemany("""
                INSERT OR REPLACE INTO chunk_embeddings
                (content_hash, dimension, model_name, vector_blob, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, rows)
            conn.commit()

    def count(self) -> int:
        with self._get_connection() as conn:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM chunk_embeddings")
            return cur.fetchone()[0]
