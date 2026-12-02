"""
Phase 3 RAG Drift Response Evaluator.

Evaluates actual backend RAG responses without fabricating scores or labels:
  - Groundedness score (context token overlap + citation precision where cited)
  - Abstention / clarification detection for OOD, ambiguous, and future temporal queries
  - Out-of-domain signal detection (low retrieval similarity + abstention / OOD bank flag)
  - Keyword recall strictly for questions with verified campus `reference_keywords` (None otherwise)
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "in", "is", "it", "of", "on", "or", "that", "the", "to", "was", "were", "will",
    "with", "this", "these", "those", "their", "its", "can", "also", "into", "per",
    "not", "all", "under", "who", "what", "when", "where", "which", "how", "does",
}

_ABSTENTION_PHRASES = (
    "cannot verify",
    "not available",
    "not mentioned",
    "not found",
    "no information",
    "does not contain",
    "do not have",
    "don't have",
    "outside the scope",
    "unrelated to",
    "no relevant",
    "not provided in",
    "cannot answer",
    "unable to verify",
    "please clarify",
    "could you clarify",
    "please specify",
    "insufficient information",
    "not specified",
    "not covered",
    "no record",
)


def _tokens(text: str) -> set[str]:
    toks = re.findall(r"[a-z0-9]{2,}", (text or "").lower())
    return {t for t in toks if t not in _STOPWORDS}


def compute_context_overlap(answer: str, contexts: List[str]) -> float:
    ans_toks = _tokens(answer)
    if not ans_toks or not contexts:
        return 0.0
    ctx_toks = _tokens(" ".join(contexts))
    if not ctx_toks:
        return 0.0
    return round(len(ans_toks & ctx_toks) / len(ans_toks), 4)


def detect_abstention_or_clarification(answer: str) -> bool:
    lower = (answer or "").lower()
    return any(p in lower for p in _ABSTENTION_PHRASES)


def compute_keyword_recall(answer: str, reference_keywords: List[str]) -> Optional[float]:
    if not reference_keywords:
        return None
    lower = (answer or "").lower()
    hits = sum(1 for kw in reference_keywords if kw.lower() in lower)
    return round(hits / len(reference_keywords), 4)


def evaluate_response(question_item: Dict[str, Any], api_response: Dict[str, Any]) -> Dict[str, Any]:
    """Computes real groundedness, retrieval outcome, OOD detection, and validation status."""
    answer = (api_response.get("answer") or "").strip()
    contexts = api_response.get("retrieval_context") or []
    ret_count = int(api_response.get("retrieved_chunk_count", 0))
    ret_scores = [float(s) for s in (api_response.get("retrieval_scores") or []) if s is not None]
    top_score = round(max(ret_scores), 6) if ret_scores else 0.0
    mean_score = round(sum(ret_scores) / len(ret_scores), 6) if ret_scores else 0.0

    cit_prec = api_response.get("citation_precision")
    ctx_overlap = compute_context_overlap(answer, contexts)
    if cit_prec is not None:
        groundedness = round(0.5 * float(cit_prec) + 0.5 * ctx_overlap, 4)
    else:
        groundedness = ctx_overlap

    abstained = detect_abstention_or_clarification(answer)
    ref_kws = question_item.get("reference_keywords") or []
    kw_recall = compute_keyword_recall(answer, ref_kws)

    # Out-of-domain / unsupported detection signal (calibrated on RRF score scale & abstention)
    is_ood_item = bool(question_item.get("is_out_of_domain", False))
    low_ret_signal = (ret_count == 0) or (top_score > 0 and top_score < 0.016)
    flagged_ood = bool(abstained or low_ret_signal or (is_ood_item and groundedness < 0.45))

    # Honest outcome classification
    if not answer:
        validation_status = "FAIL"
        outcome_note = "Empty generated answer"
    elif is_ood_item:
        if abstained:
            validation_status = "PASS"
            outcome_note = "Appropriately abstained/qualified out-of-domain query"
        else:
            validation_status = "PARTIAL"
            outcome_note = "Answered OOD query without explicit abstention (unsupported answer risk)"
    elif question_item.get("category") in ("ambiguity", "temporal") and not ref_kws:
        if abstained:
            validation_status = "PASS"
            outcome_note = "Appropriately qualified or requested clarification"
        else:
            validation_status = "PARTIAL"
            outcome_note = "Responded without explicit clarification/temporal caveat"
    else:
        if ret_count == 0:
            validation_status = "PARTIAL"
            outcome_note = "Empty retrieval"
        elif kw_recall is not None and kw_recall >= 0.5 and groundedness >= 0.35:
            validation_status = "PASS"
            outcome_note = "Grounded campus answer with expected keyword coverage"
        elif groundedness >= 0.30:
            validation_status = "PARTIAL"
            outcome_note = "Grounded context retrieved; partial keyword overlap or drift degradation"
        else:
            validation_status = "PARTIAL"
            outcome_note = "Low groundedness under drift perturbation"

    return {
        "top_retrieval_score": top_score,
        "mean_retrieval_score": mean_score,
        "retrieved_chunk_count": ret_count,
        "context_overlap": ctx_overlap,
        "groundedness": groundedness,
        "citation_precision": float(cit_prec) if cit_prec is not None else None,
        "is_grounded_flag": bool(api_response.get("is_grounded", False)),
        "abstained_or_clarified": abstained,
        "flagged_out_of_domain": flagged_ood,
        "keyword_recall": kw_recall,
        "validation_status": validation_status,
        "outcome_note": outcome_note,
    }
