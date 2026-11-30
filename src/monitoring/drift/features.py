"""
Privacy-Preserving Feature Extraction for Online Drift Monitoring.
Extracts strictly bounded numerical features from RAG interactions without exposing
raw query texts, student PII, USNs, or confidential institutional communications.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

# Pre-compiled categorical keyword patterns for topic indexing
_CATEGORY_PATTERNS = {
    1.0: re.compile(r"\b(placement|salary|ctc|package|company|recruit|intern|job|offer|tier|lmpp)\b", re.IGNORECASE),
    2.0: re.compile(r"\b(admission|fee|quota|comedk|kcet|mgmt|management|seat|eligibility)\b", re.IGNORECASE),
    3.0: re.compile(r"\b(exam|see|cie|grade|credits|gpa|sgpa|cgpa|marks|backlog|hall ticket|timetable|schedule)\b", re.IGNORECASE),
    4.0: re.compile(r"\b(cse|ise|ece|eee|mech|civil|dept|department|hod|faculty|professor|syllabus|curriculum)\b", re.IGNORECASE),
}

_KNOWN_ENTITIES = re.compile(
    r"\b(RVCE|CSE|ISE|ECE|EEE|MECH|CIVIL|AI|ML|Subramanya|Principal|Dean|HOD|Autonomous|VTU|IEEE|ACM|LMPP)\b",
    re.IGNORECASE,
)


def extract_query_features(
    query: str,
    retrieved_contexts: Optional[List[Any]] = None,
    timings: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    """
    Transforms a user query and RAG execution metadata into privacy-safe numerical features.
    
    Guarantees:
      - Never includes raw query strings or user identities.
      - Returns exclusively finite floating-point values suitable for ADWIN/KSWIN.
    """
    clean_query = query.strip() if query else ""
    words = clean_query.split()
    
    # 1. Text Structural Metrics
    char_len = float(len(clean_query))
    word_len = float(len(words))
    
    # 2. Entity & Token Richness
    entities = _KNOWN_ENTITIES.findall(clean_query)
    entity_count = float(len(entities))
    
    alpha_tokens = [w for w in re.split(r"[^a-zA-Z0-9]", clean_query) if len(w) >= 2]
    keyword_count = float(len(alpha_tokens))
    
    # 3. Topic Category Encoding (Discrete float 0.0 - 4.0)
    category_index = 0.0  # Default General Campus Query
    for cat_id, pattern in _CATEGORY_PATTERNS.items():
        if pattern.search(clean_query):
            category_index = cat_id
            break
            
    # 4. Retrieval Dimensions
    retrieved_count = float(len(retrieved_contexts)) if retrieved_contexts else 0.0
    
    # 5. Execution Timings
    timing_map = timings or {}
    retrieval_latency = float(timing_map.get("retrieval_latency_seconds", 0.0))
    context_latency = float(timing_map.get("context_assembly_latency_seconds", 0.0))
    llm_latency = float(timing_map.get("llm_generation_latency_seconds", 0.0))
    total_latency = float(timing_map.get("total_query_latency_seconds", 0.0))
    
    return {
        "query_char_len": char_len,
        "query_word_len": word_len,
        "entity_count": entity_count,
        "keyword_count": keyword_count,
        "category_index": category_index,
        "retrieved_chunks_count": retrieved_count,
        "retrieval_latency_seconds": retrieval_latency,
        "context_assembly_latency_seconds": context_latency,
        "llm_generation_latency_seconds": llm_latency,
        "total_query_latency_seconds": total_latency,
    }
