"""Duplicate detection without destructive deletion:
- Exact duplicate detection (SHA-256 of normalized content)
- Near-duplicate detection (MinHash / Jaccard similarity over word shingles)
- Source-aware duplicate classification and tagging
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Iterable
from src.common import sha256_text

def get_shingles(text: str, k: int = 3) -> set[str]:
    """Tokenize and return word k-shingles."""
    words = re.findall(r"\w+", (text or "").lower())
    if len(words) < k:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i:i+k]) for i in range(len(words) - k + 1)}

def jaccard_similarity(s1: set[str], s2: set[str]) -> float:
    if not s1 or not s2:
        return 0.0
    u = len(s1 | s2)
    return len(s1 & s2) / u if u > 0 else 0.0

class DuplicateDetector:
    def __init__(self, near_dup_threshold: float = 0.85):
        self.threshold = near_dup_threshold
        self.exact_hashes = defaultdict(list)
        self.shingles_by_doc = {}
        self.doc_registry = {}

    def register_document(self, doc_id: str, content: str, source_type: str, metadata: dict | None = None):
        """Register document without modifying or deleting anything."""
        chash = sha256_text(content.strip())
        self.exact_hashes[chash].append(doc_id)
        shingles = get_shingles(content)
        self.shingles_by_doc[doc_id] = shingles
        self.doc_registry[doc_id] = {
            "doc_id": doc_id,
            "source_type": source_type,
            "content_hash": chash,
            "content_len": len(content),
            "metadata": metadata or {}
        }

    def detect_exact_duplicates(self) -> list[dict]:
        exact_groups = []
        for chash, doc_ids in self.exact_hashes.items():
            if len(doc_ids) > 1:
                exact_groups.append({
                    "content_hash": chash,
                    "count": len(doc_ids),
                    "doc_ids": doc_ids,
                    "sources": [self.doc_registry[d]["source_type"] for d in doc_ids]
                })
        return exact_groups

    def detect_near_duplicates(self, candidate_pairs: Iterable[tuple[str, str]] | None = None) -> list[dict]:
        """Detect near-duplicates with Jaccard similarity >= threshold."""
        near_dups = []
        doc_ids = list(self.doc_registry.keys())
        
        # If candidate pairs provided, evaluate only those.
        # Otherwise group by length bucket to avoid O(N^2) comparison.
        if candidate_pairs is None:
            # Group by approximate shingle size
            by_size = defaultdict(list)
            for d in doc_ids:
                s_len = len(self.shingles_by_doc[d])
                # bucket by ~20% size variation
                b = s_len // 20
                by_size[b].append(d)
                by_size[b+1].append(d)
            
            pairs_to_check = set()
            for b, ids in by_size.items():
                for i in range(len(ids)):
                    for j in range(i + 1, min(i + 25, len(ids))):
                        d1, d2 = ids[i], ids[j]
                        if d1 != d2 and self.doc_registry[d1]["content_hash"] != self.doc_registry[d2]["content_hash"]:
                            pairs_to_check.add(tuple(sorted([d1, d2])))
        else:
            pairs_to_check = candidate_pairs

        for d1, d2 in pairs_to_check:
            s1 = self.shingles_by_doc[d1]
            s2 = self.shingles_by_doc[d2]
            if not s1 or not s2:
                continue
            sim = jaccard_similarity(s1, s2)
            if sim >= self.threshold:
                near_dups.append({
                    "doc_id_1": d1,
                    "doc_id_2": d2,
                    "source_1": self.doc_registry[d1]["source_type"],
                    "source_2": self.doc_registry[d2]["source_type"],
                    "similarity": round(sim, 4)
                })
        return near_dups
