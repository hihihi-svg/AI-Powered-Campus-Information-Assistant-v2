"""Grounding, citation and evidence-relevance utilities for the RAG answer generator.

Everything here is deterministic and model-free (no extra model / reranker is introduced):
- citation parsing that understands the context block format ("[Document ID: x | Chunk ID: y | ...]")
- strict citation verification (exact IDs only, no substring matching)
- query/evidence lexical relevance gate (irrelevant retrieved documents cannot justify an answer)
- claim-level lexical support check (numbers, e-mails, phone numbers and content words must appear in evidence)
- near-duplicate chunk removal so repeated records do not produce repetitive answers
"""
from __future__ import annotations

import re
from typing import Any

STOPWORDS = set("""
a an and are as at be been being by can could did do does for from had has have how i if in into is it its of on or
our should so such that the their them then there these they this those to was we were what when where which who whom
whose why will with would you your about any all also am been but than too very per via vs
rvce rv college engineering bengaluru bangalore please tell give show list
""".split())

_ID_CHARS = r"[A-Za-z0-9_\-\.:]+"
_BRACKET = re.compile(r"\[([^\[\]\n]{2,400})\]")
_ID_FIELD = re.compile(rf"(?:Document ID|Chunk ID|Doc ID|Source ID)\s*:\s*({_ID_CHARS})", re.I)
_ID_ONLY = re.compile(rf"^({_ID_CHARS})$")
_ID_PREFIXES = ("chk_", "doc_", "pdf_doc_", "att_", "email_", "doc")


def extract_citation_ids(text: str) -> list[str]:
    """Extract cited identifiers from model output.

    Accepts "[chk_x]", "[doc_y]", "[Document ID: a | Chunk ID: b | Source: c]" and "[id](url)" forms.
    Free-text brackets such as "[1]" or "[Note]" are ignored (they are not identifiers).
    """
    out: list[str] = []
    for m in _BRACKET.finditer(text or ""):
        inner = m.group(1).strip()
        ids = _ID_FIELD.findall(inner)
        if not ids:
            first = inner.split("|")[0].strip()
            if _ID_ONLY.match(first) and (first.startswith(_ID_PREFIXES) or "_" in first):
                ids = [first]
        out.extend(ids)
    return list(dict.fromkeys(out))


def valid_ids_from_chunks(chunks: list[dict[str, Any]]) -> set[str]:
    ids: set[str] = set()
    for c in chunks:
        for k in ("chunk_id", "document_id", "source_id"):
            if c.get(k):
                ids.add(str(c[k]))
    return ids


def chunk_text(c: dict[str, Any]) -> str:
    return (c.get("content") or c.get("text") or "")


def _stem(w: str) -> str:
    for suf in ("ing", "ies", "es", "ed", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


def content_words(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z0-9\-\.]*|\d+(?:\.\d+)?", (text or "").lower())
    return [_stem(w.strip(".-")) for w in words if w.strip(".-") not in STOPWORDS and len(w.strip(".-")) > 2]


def query_relevance(query: str, chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Lexical coverage of the query's content words by retrieved evidence (title + body + url)."""
    q = list(dict.fromkeys(content_words(query)))
    if not q:
        return {"query_terms": [], "best_coverage": 1.0, "best_chunk_id": None, "per_chunk": []}
    per = []
    for c in chunks:
        blob = " ".join([str(c.get("title") or ""), chunk_text(c), str(c.get("source_url") or "")])
        cw = set(content_words(blob))
        matched = [t for t in q if t in cw]
        per.append({"chunk_id": c.get("chunk_id"), "coverage": round(len(matched) / len(q), 3), "matched": matched})
    best = max(per, key=lambda x: x["coverage"]) if per else {"coverage": 0.0, "chunk_id": None}
    return {"query_terms": q, "best_coverage": best["coverage"], "best_chunk_id": best.get("chunk_id"), "per_chunk": per}


def dedupe_chunks(chunks: list[dict[str, Any]], jaccard_threshold: float = 0.9) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Drop retrieved chunks whose body is identical / near-identical to a higher-ranked one."""
    kept: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    sigs: list[set[str]] = []
    for c in chunks:
        body = re.sub(r"^\[[^\]\n]*\]\n", "", chunk_text(c))
        words = re.findall(r"\w+", body.lower())
        sh = {" ".join(words[i:i + 4]) for i in range(max(1, len(words) - 3))} if words else set()
        dup_of = None
        for k, s in zip(kept, sigs):
            if sh and s and len(sh & s) / len(sh | s) >= jaccard_threshold:
                dup_of = k.get("chunk_id")
                break
        if dup_of:
            dropped.append({"chunk_id": c.get("chunk_id"), "duplicate_of": dup_of})
        else:
            kept.append(c)
            sigs.append(sh)
    return kept, dropped


_NUM = re.compile(r"(?<![\w/.])\d[\d,]*(?:\.\d+)?%?(?![\w/])")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?:\+?\d[\d\-\s/()]{7,}\d)")
_REFUSAL = re.compile(r"do(?:es)? not contain (?:sufficient|enough) information|could not be verified|cannot be verified|"
                      r"not (?:available|provided|mentioned|found) in the (?:available |given |provided )?"
                      r"(?:campus )?(?:records|context|evidence)", re.I)
_SKIP_LINE = re.compile(r"^\s*(?:\*\*)?(?:direct answer|detailed explanation|source references?|important exceptions[^:]*|"
                        r"sources?|references?)\s*:?(?:\*\*)?\s*$", re.I)


def is_refusal(text: str) -> bool:
    return bool(_REFUSAL.search(text or ""))


def _norm_num(s: str) -> str:
    return s.replace(",", "").rstrip("%").rstrip(".")


def assess_support(answer: str, evidence_chunks: list[dict[str, Any]], min_sentence_support: float = 0.5) -> dict[str, Any]:
    """Claim-level lexical support check against evidence text.

    A sentence is *unsupported* when it has >= 4 content words and fewer than `min_sentence_support`
    of them (stemmed) occur in the evidence. Numbers / e-mails / phone numbers in the answer must occur
    verbatim in the evidence, otherwise they are reported as unsupported specifics.
    This is a conservative lexical check, not a semantic entailment model.
    """
    evidence = "\n".join(f"{c.get('title') or ''}\n{chunk_text(c)}\n{c.get('source_url') or ''}" for c in evidence_chunks)
    ev_words = set(content_words(evidence))
    ev_flat = re.sub(r"[\s,]", "", evidence.lower())
    ev_nums = {_norm_num(n) for n in _NUM.findall(evidence)}

    body = re.sub(r"\[[^\[\]\n]{2,400}\](?:\([^)]*\))?", " ", answer or "")
    body = re.sub(r"\(https?://[^)\s]+\)", " ", body)
    unsupported_sentences, checked = [], 0
    for line in body.split("\n"):
        if not line.strip() or _SKIP_LINE.match(line):
            continue
        line = re.sub(r"[*_`#>]+", " ", line)
        for sent in re.split(r"(?<=[.!?])\s+", line):
            cw = content_words(sent)
            if len(cw) < 4:
                continue
            checked += 1
            ratio = sum(1 for w in cw if w in ev_words) / len(cw)
            if ratio < min_sentence_support:
                unsupported_sentences.append({"sentence": sent.strip()[:240], "support_ratio": round(ratio, 2)})
    bad_numbers = []
    for n in _NUM.findall(re.sub(r"\(https?://[^)\s]+\)", " ", body)):
        nn = _norm_num(n)
        if len(nn) >= 2 and nn not in ev_nums and nn not in ev_flat:
            bad_numbers.append(n)
    bad_emails = [e for e in _EMAIL.findall(body) if e.lower() not in evidence.lower()]
    bad_phones = []
    for p in _PHONE.findall(body):
        digits = re.sub(r"\D", "", p)
        if len(digits) >= 8 and digits not in re.sub(r"\D", "", evidence):
            bad_phones.append(p.strip())
    supported = not unsupported_sentences and not bad_numbers and not bad_emails and not bad_phones
    return {
        "sentences_checked": checked,
        "unsupported_sentences": unsupported_sentences,
        "unsupported_numbers": list(dict.fromkeys(bad_numbers)),
        "unsupported_emails": list(dict.fromkeys(bad_emails)),
        "unsupported_phones": list(dict.fromkeys(bad_phones)),
        "supported": supported,
        "method": "lexical_overlap (not a semantic entailment check)",
    }


def verify_citations(citations: list[str], chunks: list[dict[str, Any]]) -> dict[str, Any]:
    """Exact-ID verification. Precision is None (not evaluated) when the answer has no citations."""
    valid = valid_ids_from_chunks(chunks)
    verified = [c for c in citations if c in valid]
    unverified = [c for c in citations if c not in valid]
    return {
        "all_citations": citations,
        "verified_citations": verified,
        "unverified_citations": unverified,
        "precision": (len(verified) / len(citations)) if citations else None,
        "status": "evaluated" if citations else "no_citations_provided",
    }


def grounding_status(
    *, refusal: bool, citations: list[str], validation: dict[str, Any], support: dict[str, Any] | None
) -> tuple[str, bool]:
    """Return (status, is_grounded).

    Grounding requires:
    1. If refusal: grounded (sufficient disclaimer).
    2. Zero unverified citations (every cited document must exist in evidence).
    3. If citations were provided and all verified: grounded (is_grounded = True).
    4. If no citations provided: ungrounded (is_grounded = False, precision = None).
    Evidence support (lexical sentence check) is kept as advisory metadata in evidence_support.
    """
    if refusal:
        return "refusal_insufficient_evidence", True
    if validation["unverified_citations"]:
        return "unverified_citations", False
    if not citations:
        return "uncited", False
    return "grounded", True
