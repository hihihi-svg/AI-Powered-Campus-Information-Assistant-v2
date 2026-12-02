"""
Phase 3 Multi-Dimensional RAG Drift Detection Engine.

Computes defensible statistical, embedding, retrieval, language, topic,
input-quality, complexity, out-of-domain, temporal, combined, and concept-drift
indicators using pure Python math (zero extra heavy dependencies on the 2-vCPU Azure VM).

Baseline construction:
  Stage 1 (`baseline` category, DRIFT_A01–DRIFT_A08) establishes reference distributions
  for query length, embedding centroid (BAAI/bge-small-en-v1.5), retrieval similarity,
  language distribution, topic distribution, complexity, and input quality.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")
_HINGLISH_MARKERS = {"mein", "kaise", "hain", "kaunse", "kya", "hota", "agar", "toh", "bhai", "uska", "aur", "kaha", "milega", "wala", "ke", "liye"}
_KANGLISH_MARKERS = {"enu", "ide", "mattu", "alli", "irutta", "elli", "eshtu", "agutte", "adhu", "yavaga", "idhu"}
_TEMPORAL_MARKERS = {
    "today", "yesterday", "this week", "this month", "next week", "next wk", "current",
    "latest", "updated", "rescheduled", "revised", "outdated", "old", "founded", "scheme",
    "2018", "2021", "2022", "2023", "2024", "2025", "2026", "2027", "2028", "2029", "2030",
}
_COMPLEXITY_MARKERS = {
    "compare", "distinguish", "combine", "cross-reference", "cross-check", "evaluate",
    "first", "then", "finally", "constraints", "sequence", "versus", "vs", "between",
    "recommend", "structured", "against",
}
_REPEATED_CHAR_RE = re.compile(r"(.)\1{2,}", re.IGNORECASE)
_LEET_OR_CORRUPT_RE = re.compile(r"[a-z]+[0-9]+[a-z]*", re.IGNORECASE)


def detect_language_group(query: str) -> str:
    """Detects script and code-mixing language group deterministically."""
    has_hi_script = bool(_DEVANAGARI_RE.search(query))
    has_kn_script = bool(_KANNADA_RE.search(query))
    words = set(re.findall(r"[a-zA-Z]+", query.lower()))
    has_hinglish = len(words & _HINGLISH_MARKERS) >= 2
    has_kanglish = len(words & _KANGLISH_MARKERS) >= 2
    has_en_words = len(words - _HINGLISH_MARKERS - _KANGLISH_MARKERS) >= 2

    if (has_hi_script or has_hinglish) and (has_kn_script or has_kanglish):
        return "multilingual"
    if has_kn_script and has_en_words:
        return "kn_en"
    if has_kn_script:
        return "kn"
    if has_hi_script and has_en_words:
        return "hi_en"
    if has_hi_script:
        return "hi"
    if has_kanglish and has_en_words:
        return "kn_en"
    if has_kanglish:
        return "translit"
    if has_hinglish and has_en_words:
        return "hinglish"
    return "en"


def compute_query_complexity(query: str) -> float:
    """Normalized query complexity score in [0.0, 1.0]."""
    words = re.findall(r"\S+", query.strip())
    w_count = len(words)
    lower = query.lower()
    clauses = lower.count(" and ") + lower.count(",") + lower.count(";") + lower.count("?")
    marker_hits = sum(1 for m in _COMPLEXITY_MARKERS if m in lower)
    subq_hits = len(re.findall(r"\(\d+\)", query))

    len_score = min(1.0, w_count / 35.0)
    clause_score = min(1.0, clauses / 5.0)
    marker_score = min(1.0, (marker_hits + subq_hits) / 4.0)
    return round(min(1.0, 0.45 * len_score + 0.30 * clause_score + 0.25 * marker_score), 4)


def compute_input_quality(query: str) -> float:
    """Normalized input quality score in [0.0, 1.0] (1.0=clean, lower=corrupted/noisy)."""
    q = query.strip()
    if not q:
        return 0.0
    penalty = 0.0
    # 1. Repeated characters (e.g., "rvceeee", "plssss")
    rep_hits = len(_REPEATED_CHAR_RE.findall(q))
    penalty += min(0.35, rep_hits * 0.12)
    # 2. Alphanumeric leetspeak corruption (e.g., "rvc3", excluding valid years/codes like 2024/560059)
    corrupt_toks = [t for t in _LEET_OR_CORRUPT_RE.findall(q) if not re.fullmatch(r"(1rv\d{2}[a-z]{2}\d{3}|20\d{2})", t.lower())]
    penalty += min(0.25, len(corrupt_toks) * 0.15)
    # 3. Missing terminal punctuation on long Latin queries
    if not _DEVANAGARI_RE.search(q) and not _KANNADA_RE.search(q):
        if q[-1] not in ".?!":
            penalty += 0.12
        # All lowercase multi-word sentence without capitalization
        if q == q.lower() and len(q.split()) >= 5:
            penalty += 0.12
        # Multiple consecutive question marks
        if "??" in q:
            penalty += 0.10
        # Consonant-heavy vowel-starved abbreviations (e.g., admssn, eligblty, plcmntt, librry)
        latin_toks = re.findall(r"[a-zA-Z]{4,}", q.lower())
        no_vowel_toks = [t for t in latin_toks if not re.search(r"[aeiou]", t) and t not in ("rvce", "kcet", "mtech", "btech", "sgpa", "cgpa", "nsar", "rsst", "http", "https")]
        low_vowel_toks = [t for t in latin_toks if len(t) >= 5 and (sum(1 for c in t if c in "aeiou") / len(t)) < 0.20 and t not in ("rvce", "mtech", "btech", "pgcet", "rsst")]
        penalty += min(0.35, len(no_vowel_toks) * 0.12 + len(low_vowel_toks) * 0.08)
        # Slang / SMS shorthand tokens
        sms_hits = len(set(re.findall(r"[a-z]+", q.lower())) & {"u", "ur", "wat", "plsss", "plsssss", "plssss", "asap", "wk", "abt", "sum", "nd", "whr", "bro", "yo"})
        penalty += min(0.25, sms_hits * 0.08)
    return round(max(0.0, 1.0 - min(1.0, penalty)), 4)


def has_temporal_signal(query: str) -> bool:
    lower = query.lower()
    return any(m in lower for m in _TEMPORAL_MARKERS)


def cosine_distance(vec_a: List[float], vec_b: List[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    na = math.sqrt(sum(a * a for a in vec_a))
    nb = math.sqrt(sum(b * b for b in vec_b))
    if na == 0.0 or nb == 0.0:
        return 1.0
    cos_sim = max(-1.0, min(1.0, dot / (na * nb)))
    return round(max(0.0, 1.0 - cos_sim), 4)


def vector_mean(vectors: List[List[float]]) -> List[float]:
    if not vectors:
        return []
    dim = len(vectors[0])
    acc = [0.0] * dim
    for v in vectors:
        for i in range(dim):
            acc[i] += v[i]
    n = float(len(vectors))
    return [x / n for x in acc]


def l2_distance(vec_a: List[float], vec_b: List[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    return round(math.sqrt(sum((a - b) ** 2 for a, b in zip(vec_a, vec_b))), 4)


def population_stability_index(expected: List[float], actual: List[float], bins: int = 5) -> float:
    """Population Stability Index (PSI) between baseline and current continuous samples."""
    if len(expected) < 2 or len(actual) < 2:
        return 0.0
    lo = min(min(expected), min(actual))
    hi = max(max(expected), max(actual))
    if hi <= lo:
        return 0.0
    step = (hi - lo) / bins
    eps = 1e-4
    psi = 0.0
    n_exp = float(len(expected))
    n_act = float(len(actual))
    for b in range(bins):
        b_lo = lo + b * step
        b_hi = hi + 1e-9 if b == bins - 1 else lo + (b + 1) * step
        p_e = sum(1 for x in expected if b_lo <= x < b_hi) / n_exp
        p_a = sum(1 for x in actual if b_lo <= x < b_hi) / n_act
        p_e = max(eps, p_e)
        p_a = max(eps, p_a)
        psi += (p_a - p_e) * math.log(p_a / p_e)
    return round(max(0.0, psi), 4)


def two_sample_ks_statistic(sample_a: List[float], sample_b: List[float]) -> float:
    """Two-sample Kolmogorov-Smirnov D statistic in [0.0, 1.0]."""
    if not sample_a or not sample_b:
        return 0.0
    sa = sorted(sample_a)
    sb = sorted(sample_b)
    na, nb = len(sa), len(sb)
    all_vals = sorted(set(sa + sb))
    max_d = 0.0
    ia = ib = 0
    for v in all_vals:
        while ia < na and sa[ia] <= v:
            ia += 1
        while ib < nb and sb[ib] <= v:
            ib += 1
        d = abs((ia / na) - (ib / nb))
        if d > max_d:
            max_d = d
    return round(max_d, 4)


def jensen_shannon_divergence(counts_p: Dict[str, int], counts_q: Dict[str, int]) -> float:
    """Normalized Jensen-Shannon Divergence in [0.0, 1.0] (base-2 log)."""
    keys = set(counts_p.keys()) | set(counts_q.keys())
    tot_p = sum(counts_p.values())
    tot_q = sum(counts_q.values())
    if not keys or tot_p == 0 or tot_q == 0:
        return 0.0
    jsd = 0.0
    for k in keys:
        p = counts_p.get(k, 0) / tot_p
        q = counts_q.get(k, 0) / tot_q
        m = 0.5 * (p + q)
        if p > 0 and m > 0:
            jsd += 0.5 * p * math.log2(p / m)
        if q > 0 and m > 0:
            jsd += 0.5 * q * math.log2(q / m)
    return round(max(0.0, min(1.0, jsd)), 4)


def classify_severity(score: float, thresholds: Dict[str, float]) -> str:
    if score >= thresholds.get("severe", 0.60):
        return "severe"
    if score >= thresholds.get("moderate", 0.35):
        return "moderate"
    if score >= thresholds.get("mild", 0.15):
        return "mild"
    return "nominal"


class Phase3DriftDetector:
    """Stateful multi-detector engine comparing live drift stages against Stage-1 baseline."""

    def __init__(self, thresholds: Dict[str, Dict[str, float]]):
        self.thresholds = thresholds
        self.baseline_word_lens: List[float] = []
        self.baseline_embeddings: List[List[float]] = []
        self.baseline_centroid: List[float] = []
        self.baseline_retrieval_sims: List[float] = []
        self.baseline_groundedness: List[float] = []
        self.baseline_complexity: List[float] = []
        self.baseline_input_quality: List[float] = []
        self.baseline_lang_counts: Counter = Counter()
        self.baseline_topic_counts: Counter = Counter()
        self.baseline_kw_recalls: List[float] = []

        self.all_word_lens: List[float] = []
        self.all_embeddings: List[List[float]] = []
        self.all_retrieval_sims: List[float] = []
        self.all_groundedness: List[float] = []
        self.all_complexity: List[float] = []
        self.all_input_quality: List[float] = []
        self.all_embedding_dists: List[float] = []
        self.all_lang_counts: Counter = Counter()
        self.all_topic_counts: Counter = Counter()
        self.all_ood_flags: List[int] = []
        self.all_empty_flags: List[int] = []
        self.all_temporal_flags: List[int] = []
        self.all_labeled_kw_recalls: List[float] = []
        self.unlabeled_count: int = 0

        self.per_category: Dict[str, Dict[str, List[float]]] = defaultdict(
            lambda: defaultdict(list)
        )

    def observe(
        self,
        *,
        query: str,
        category: str,
        stage: str,
        embedding: Optional[List[float]],
        top_retrieval_score: float,
        retrieved_chunk_count: int,
        groundedness: float,
        is_flagged_ood: bool,
        keyword_recall: Optional[float],
    ) -> Dict[str, Any]:
        """Ingests one executed synthetic query and recomputes all drift detector scores."""
        word_len = float(len(query.split()))
        lang = detect_language_group(query)
        complexity = compute_query_complexity(query)
        input_quality = compute_input_quality(query)
        temporal_flag = 1 if has_temporal_signal(query) else 0
        empty_flag = 1 if retrieved_chunk_count == 0 else 0
        ood_flag = 1 if is_flagged_ood else 0

        is_baseline = (stage == "stage_1_normal" or category == "baseline")
        if is_baseline:
            self.baseline_word_lens.append(word_len)
            if embedding:
                self.baseline_embeddings.append(embedding)
                self.baseline_centroid = vector_mean(self.baseline_embeddings)
            self.baseline_retrieval_sims.append(top_retrieval_score)
            self.baseline_groundedness.append(groundedness)
            self.baseline_complexity.append(complexity)
            self.baseline_input_quality.append(input_quality)
            self.baseline_lang_counts[lang] += 1
            self.baseline_topic_counts[category] += 1
            if keyword_recall is not None:
                self.baseline_kw_recalls.append(keyword_recall)

        emb_dist = cosine_distance(embedding, self.baseline_centroid) if (embedding and self.baseline_centroid) else 0.0

        self.all_word_lens.append(word_len)
        if embedding:
            self.all_embeddings.append(embedding)
        self.all_retrieval_sims.append(top_retrieval_score)
        self.all_groundedness.append(groundedness)
        self.all_complexity.append(complexity)
        self.all_input_quality.append(input_quality)
        self.all_embedding_dists.append(emb_dist)
        self.all_lang_counts[lang] += 1
        self.all_topic_counts[category] += 1
        self.all_ood_flags.append(ood_flag)
        self.all_empty_flags.append(empty_flag)
        self.all_temporal_flags.append(temporal_flag)

        if keyword_recall is not None:
            self.all_labeled_kw_recalls.append(keyword_recall)
        else:
            self.unlabeled_count += 1

        cat_bucket = self.per_category[category]
        cat_bucket["retrieval_similarity"].append(top_retrieval_score)
        cat_bucket["groundedness"].append(groundedness)
        cat_bucket["embedding_distance"].append(emb_dist)
        cat_bucket["complexity"].append(complexity)
        cat_bucket["input_quality"].append(input_quality)

        # Compute all 12 detector scores against Stage-1 baseline
        psi_val = population_stability_index(self.baseline_word_lens, self.all_word_lens)
        emb_mean_dist = round(sum(self.all_embedding_dists) / len(self.all_embedding_dists), 4)
        curr_centroid = vector_mean(self.all_embeddings) if self.all_embeddings else []
        centroid_shift = l2_distance(self.baseline_centroid, curr_centroid) if (self.baseline_centroid and curr_centroid) else 0.0
        ret_ks = two_sample_ks_statistic(self.baseline_retrieval_sims, self.all_retrieval_sims)
        lang_jsd = jensen_shannon_divergence(dict(self.baseline_lang_counts), dict(self.all_lang_counts))
        topic_jsd = jensen_shannon_divergence(dict(self.baseline_topic_counts), dict(self.all_topic_counts))
        iq_drift = round(max(0.0, (sum(self.baseline_input_quality) / max(1, len(self.baseline_input_quality))) - (sum(self.all_input_quality) / len(self.all_input_quality))), 4)
        base_comp = sum(self.baseline_complexity) / max(1, len(self.baseline_complexity))
        curr_comp = sum(self.all_complexity) / len(self.all_complexity)
        comp_drift = round(max(0.0, curr_comp - base_comp), 4)
        ood_rate = round(sum(self.all_ood_flags) / len(self.all_ood_flags), 4)
        empty_rate = round(sum(self.all_empty_flags) / len(self.all_empty_flags), 4)
        temporal_rate = round(sum(self.all_temporal_flags) / len(self.all_temporal_flags), 4)
        combined_idx = round(min(1.0, (emb_mean_dist + lang_jsd + iq_drift + comp_drift + ood_rate) / 3.0), 4)

        base_g = sum(self.baseline_groundedness) / max(1, len(self.baseline_groundedness))
        curr_g = sum(self.all_groundedness) / len(self.all_groundedness)
        groundedness_drop = max(0.0, base_g - curr_g)
        overall_deg = round(min(1.0, 0.35 * groundedness_drop + 0.30 * ret_ks + 0.20 * ood_rate + 0.15 * iq_drift), 4)

        scores = {
            "statistical_data_psi": psi_val,
            "embedding_cosine_drift": emb_mean_dist,
            "semantic_centroid_shift": centroid_shift,
            "retrieval_ks_drift": ret_ks,
            "language_js_divergence": lang_jsd,
            "topic_js_divergence": topic_jsd,
            "input_quality_drift": iq_drift,
            "query_complexity_drift": comp_drift,
            "out_of_domain_rate": ood_rate,
            "temporal_drift_rate": temporal_rate,
            "combined_drift_index": combined_idx,
            "overall_degradation_index": overall_deg,
        }
        detector_severities = {
            name: classify_severity(val, self.thresholds.get(name, {}))
            for name, val in scores.items()
        }

        # Honest Concept Drift reporting (Section 6.D / Rule 19)
        if self.baseline_kw_recalls and self.all_labeled_kw_recalls:
            base_kr = sum(self.baseline_kw_recalls) / len(self.baseline_kw_recalls)
            curr_kr = sum(self.all_labeled_kw_recalls) / len(self.all_labeled_kw_recalls)
            concept_drift_info = {
                "status": "PROXY_ONLY_PARTIAL_LABELS",
                "labeled_baseline_keyword_recall": round(base_kr, 4),
                "labeled_current_keyword_recall": round(curr_kr, 4),
                "proxy_recall_delta": round(curr_kr - base_kr, 4),
                "unlabeled_queries_not_verified": self.unlabeled_count,
                "note": "True concept drift requires human-annotated ground-truth answer labels across all 96 queries; keyword recall drop is reported strictly as a proxy for labeled campus queries, while unlabeled/OOD queries are NOT VERIFIED.",
            }
        else:
            concept_drift_info = {"status": "NOT_VERIFIED", "note": "Ground-truth labels unavailable."}

        cat_means = {
            "retrieval_similarity": round(sum(cat_bucket["retrieval_similarity"]) / len(cat_bucket["retrieval_similarity"]), 4),
            "groundedness": round(sum(cat_bucket["groundedness"]) / len(cat_bucket["groundedness"]), 4),
            "embedding_distance": round(sum(cat_bucket["embedding_distance"]) / len(cat_bucket["embedding_distance"]), 4),
            "query_complexity": round(sum(cat_bucket["complexity"]) / len(cat_bucket["complexity"]), 4),
            "input_quality": round(sum(cat_bucket["input_quality"]) / len(cat_bucket["input_quality"]), 4),
        }

        baseline_vs_current = {
            "retrieval_similarity": {
                "baseline": round(sum(self.baseline_retrieval_sims) / max(1, len(self.baseline_retrieval_sims)), 4),
                "current": round(sum(self.all_retrieval_sims) / len(self.all_retrieval_sims), 4),
            },
            "groundedness": {
                "baseline": round(base_g, 4),
                "current": round(curr_g, 4),
            },
            "embedding_distance": {
                "baseline": 0.0,
                "current": emb_mean_dist,
            },
            "query_complexity": {
                "baseline": round(base_comp, 4),
                "current": round(curr_comp, 4),
            },
            "input_quality": {
                "baseline": round(sum(self.baseline_input_quality) / max(1, len(self.baseline_input_quality)), 4),
                "current": round(sum(self.all_input_quality) / len(self.all_input_quality), 4),
            },
            "query_length_words": {
                "baseline": round(sum(self.baseline_word_lens) / max(1, len(self.baseline_word_lens)), 2),
                "current": round(sum(self.all_word_lens) / len(self.all_word_lens), 2),
            },
        }

        return {
            "detected_language_group": lang,
            "query_complexity": complexity,
            "input_quality": input_quality,
            "input_quality_failed": input_quality < 0.70,
            "embedding_distance": emb_dist,
            "temporal_signal": bool(temporal_flag),
            "out_of_domain_rate": ood_rate,
            "empty_retrieval_rate": empty_rate,
            "detector_scores": scores,
            "detector_severities": detector_severities,
            "category_means": cat_means,
            "language_counts": dict(self.all_lang_counts),
            "topic_counts": dict(self.all_topic_counts),
            "baseline_vs_current": baseline_vs_current,
            "concept_drift": concept_drift_info,
        }
