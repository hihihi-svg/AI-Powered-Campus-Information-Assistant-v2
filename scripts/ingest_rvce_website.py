#!/usr/bin/env python3
"""Incremental ingestion of the downloaded RVCE website pages into the existing RAG knowledge base.

Stages (all idempotent; re-running never duplicates canonical records, chunks or Qdrant points):
  extract   : read MHTML snapshots + PDFs, extract structured content, dedup, write data/extracted/rvce_website/
  canonical : append new records to data/canonical/campus_knowledge.jsonl (backup taken once)
  chunk     : chunk ONLY the new records and append to data/chunks/campus_chunks.jsonl
  index     : embed (existing SQLite cache) + upsert new points into the existing Qdrant collection

Usage:  .venv\\Scripts\\python.exe scripts/ingest_rvce_website.py [--stages extract,canonical,chunk,index] [--src "website pages"]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.common import ROOT as COMMON_ROOT, read_jsonl, settings, sha256_file, sha256_text, utc_now, write_json  # noqa: E402
from src.cleaning.deduplication import get_shingles, jaccard_similarity  # noqa: E402
from src.cleaning.text import clean_text, learn_boilerplate  # noqa: E402
from src.extraction.mhtml_reader import read_mhtml  # noqa: E402
from src.extraction.rvce_site_extract import DOC_EXT, categorize, classify_url, extract_page  # noqa: E402
from src.normalization.canonical import (  # noqa: E402
    canonicalize_pdf_page,
    canonicalize_website_page,
    validate_canonical_record,
)
from src.normalization.metadata import normalize_academic_year  # noqa: E402

CANON = ROOT / "data" / "canonical" / "campus_knowledge.jsonl"
CANON_BACKUP = ROOT / "data" / "canonical" / "backups" / "campus_knowledge.pre_rvce_website.jsonl"
CHUNKS = ROOT / "data" / "chunks" / "campus_chunks.jsonl"
CHUNKS_BACKUP = ROOT / "data" / "chunks" / "backups" / "campus_chunks.pre_rvce_website.jsonl"
EXTRACT_DIR = ROOT / "data" / "extracted" / "rvce_website"
REPORTS = ROOT / "data" / "reports"
RUN_STATE = REPORTS / "_rvce_website_run.json"

SOURCE_CFG = {"source_id": "src_rvce_web", "source_name": "RVCE Official Website (saved pages)"}
NEAR_DUP_SAME_URL = 0.98
NEAR_DUP_CROSS_URL = 0.85


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def load_state() -> dict:
    return json.loads(RUN_STATE.read_text(encoding="utf-8")) if RUN_STATE.exists() else {}


def save_state(st: dict) -> None:
    RUN_STATE.parent.mkdir(parents=True, exist_ok=True)
    RUN_STATE.write_text(json.dumps(st, indent=2, ensure_ascii=False), encoding="utf-8")


def count_lines(p: Path) -> int:
    with open(p, "r", encoding="utf-8") as f:
        return sum(1 for ln in f if ln.strip())


# ------------------------------------------------------------------------------------ extract
def display_title(page_title: str, dept_name: str | None, dept_code: str | None, section: str | None) -> str:
    t = re.sub(r"\s+", " ", page_title or "").strip()
    t = re.sub(r"[\s\-\|–—:]+$", "", t).strip()
    generic = (not t) or len(t) < 6 or t.lower() in {"research", "faculty", "about dept", "about the department"}
    label_dept = dept_name or (dept_code.upper() if dept_code else None)
    if label_dept and label_dept.lower() not in t.lower() and (dept_code or "").lower() not in t.lower().split():
        sec = (section or "").replace("_", " ").strip()
        t = f"{t} — {label_dept}" if not generic else f"{t or sec.title()} — {label_dept} ({sec})"
    return t or "RVCE website page"


def drop_repeated_blocks(body: str) -> str:
    seen, out = set(), []
    for blk in re.split(r"\n\s*\n", body):
        key = blk.strip()
        if len(key) > 40 and key in seen:
            continue
        seen.add(key)
        out.append(blk)
    return "\n\n".join(out)


ZERO_COUNTER = re.compile(r"(?im)^(number of [^\n]+|average salary[^\n]*|maximum salary[^\n]*|highest[^\n]*)\n\n0\s*$")


def stage_extract(src: Path) -> dict:
    t0 = time.time()
    files = sorted(p for p in src.rglob("*") if p.is_file())
    by_ext = Counter(p.suffix.lower() or "(none)" for p in files)
    log(f"inventory: {len(files)} files {dict(by_ext)}")
    mhtml = [p for p in files if p.suffix.lower() in (".mhtml", ".mht")]
    html_plain = [p for p in files if p.suffix.lower() in (".html", ".htm")]
    pdfs = [p for p in files if p.suffix.lower() == ".pdf"]
    other = [p for p in files if p not in mhtml and p not in html_plain and p not in pdfs]

    pages, skipped, failures = [], [], []
    footer_urls: dict[str, str] = {}
    for i, p in enumerate(mhtml, 1):
        rel = str(p.relative_to(ROOT))
        pg = read_mhtml(p)
        if pg.error or not pg.html:
            failures.append({"file": rel, "stage": "mhtml_read", "error": pg.error or "no html"})
            continue
        try:
            d = extract_page(pg.html, pg.snapshot_url)
        except Exception as e:  # noqa: BLE001
            failures.append({"file": rel, "stage": "html_extract", "error": repr(e)})
            continue
        for m in re.finditer(r"\((https?://[^)\s]+\.(?:pdf|docx?|xlsx?|pptx?))\)", d["footer_text"], re.I):
            footer_urls[Path(m.group(1)).name.lower()] = m.group(1)
        pages.append({
            "file": rel, "file_name": p.name, "file_sha256": sha256_file(p), "file_bytes": p.stat().st_size,
            "url": pg.snapshot_url, "frame_url": pg.frame_url, "saved_at": pg.saved_date,
            "page_title": d["title"], "meta_description": d["meta_description"], "body": d["text"],
            "headings": [h["text"] for h in d["headings"]], "links": d["links"], "table_count": d["table_count"],
        })
        if i % 40 == 0:
            log(f"  extracted {i}/{len(mhtml)}")

    # boilerplate learning over unique URLs (structural lines are never treated as boilerplate)
    uniq = {}
    for pg in pages:
        uniq.setdefault(pg["url"], pg["body"])
    learned = learn_boilerplate(list(uniq.values()), min_pages=3, ratio=0.4)
    learned = {l for l in learned if not re.match(r"^(#{1,6}\s|\||[-*]\s|\d+\.\s)", l)}
    log(f"learned {len(learned)} site-wide boilerplate lines")

    for pg in pages:
        removed = 0
        kept = []
        for ln in pg["body"].split("\n"):
            if ln.strip() in learned:
                removed += 1
                continue
            kept.append(ln)
        body = drop_repeated_blocks("\n".join(kept))
        body = re.sub(r"\n{3,}", "\n\n", body).strip()
        pg["boilerplate_lines_removed"] = removed
        pg["body_clean"] = body

    # build page records
    recs = []
    for pg in pages:
        info = classify_url(pg["url"])
        body = pg["body_clean"]
        if len(re.sub(r"[#|\-\s]", "", body)) < 40:
            skipped.append({"file": pg["file"], "url": pg["url"], "reason": "empty_or_boilerplate_only", "chars": len(body)})
            continue
        title = display_title(pg["page_title"], info["department_name"], info["department_code"], info["section"])
        cat, subcat = categorize(pg["url"], pg["page_title"])
        flags = []
        if ZERO_COUNTER.search(body):
            flags.append("dynamic_counters_rendered_as_zero")
            body = (
                "[Extraction note: the numeric counters on this saved page (e.g. number of offers, average/maximum salary) "
                "appear as 0 because the page's dynamic counters were not populated in the saved snapshot. "
                "These zeros are NOT real statistics.]\n\n" + body
            )
        header = [f"Page title: {title}", f"Source URL: {pg['url']}"]
        if info["department_name"]:
            header.append(f"Department: {info['department_name']}")
        header.append(f"Page type: {cat} / {subcat}")
        content = clean_text("\n".join(header) + "\n\n" + body)
        docs = []
        seen = set()
        for l in pg["links"]:
            if DOC_EXT.search(l["url"]) and l["url"] not in seen:
                seen.add(l["url"])
                docs.append({"url": l["url"], "anchor": l["text"]})
        recs.append({
            **pg, **info, "title": title, "category": cat, "subcategory": subcat, "content": content,
            "body_hash": sha256_text(re.sub(r"\s+", " ", body).strip()), "flags": flags, "linked_documents": docs[:60],
            "domain": re.sub(r"^https?://([^/]+)/?.*$", r"\1", pg["url"] or "") or None,
            "academic_year": normalize_academic_year(title + " " + body[:600]),
        })

    # ---- dedup within the batch
    by_url = defaultdict(list)
    for r in recs:
        by_url[r["url"]].append(r)
    kept_recs, dup_log = [], []
    for url, grp in by_url.items():
        grp.sort(key=lambda r: (-len(r["body_clean"]), r["file_name"]))
        primary = grp[0]
        primary["duplicate_files"] = []
        sh_primary = get_shingles(primary["body_clean"])
        kept_recs.append(primary)
        variant_n = 1
        for other_r in grp[1:]:
            if other_r["body_hash"] == primary["body_hash"]:
                kind, sim = "exact_duplicate", 1.0
            else:
                sim = jaccard_similarity(sh_primary, get_shingles(other_r["body_clean"]))
                kind = "near_duplicate_same_url" if sim >= NEAR_DUP_SAME_URL else "url_variant_conflict"
            entry = {"kind": kind, "url": url, "kept_file": primary["file_name"], "other_file": other_r["file_name"],
                     "other_file_sha256": other_r["file_sha256"], "similarity": round(sim, 4)}
            dup_log.append(entry)
            primary["duplicate_files"].append({"file": other_r["file_name"], "kind": kind, "similarity": round(sim, 4)})
            if kind == "url_variant_conflict":
                variant_n += 1
                other_r["variant_index"] = variant_n
                other_r["duplicate_files"] = []
                other_r["flags"] = other_r["flags"] + ["url_variant_of_" + primary["file_name"]]
                kept_recs.append(other_r)
    # cross-URL duplicates (kept, flagged)
    sh = {id(r): get_shingles(r["body_clean"]) for r in kept_recs}
    cross = []
    for i in range(len(kept_recs)):
        for j in range(i + 1, len(kept_recs)):
            a, b = kept_recs[i], kept_recs[j]
            if a["url"] == b["url"]:
                continue
            if a["body_hash"] == b["body_hash"]:
                cross.append({"kind": "exact_content_different_url", "a": a["url"], "b": b["url"], "similarity": 1.0})
            else:
                sa, sb = sh[id(a)], sh[id(b)]
                if min(len(sa), len(sb)) and min(len(sa), len(sb)) / max(len(sa), len(sb)) > 0.5:
                    s = jaccard_similarity(sa, sb)
                    if s >= NEAR_DUP_CROSS_URL:
                        cross.append({"kind": "near_duplicate_different_url", "a": a["url"], "b": b["url"], "similarity": round(s, 4)})
    cross_by_url = defaultdict(list)
    for c in cross:
        cross_by_url[c["a"]].append({"url": c["b"], "kind": c["kind"], "similarity": c["similarity"]})
        cross_by_url[c["b"]].append({"url": c["a"], "kind": c["kind"], "similarity": c["similarity"]})

    # deterministic document ids
    for r in kept_recs:
        base = "doc_rvcesite_" + hashlib.sha256(r["url"].encode("utf-8")).hexdigest()[:12]
        r["document_id"] = base if not r.get("variant_index") else f"{base}_v{r['variant_index']}"
        r["extra"] = {
            "cross_url_similar_pages": cross_by_url.get(r["url"], [])[:10],
            "boilerplate_lines_removed": r["boilerplate_lines_removed"],
            "meta_description": r.get("meta_description"),
            "variant_index": r.get("variant_index"),
        }

    # ---- PDFs (existing PDF pipeline)
    pdf_records, pdf_summary = [], []
    existing_pdf_sha = set()
    existing_ids = set()
    existing_hashes = {}
    for rec in read_jsonl(CANON):
        existing_ids.add(rec["document_id"])
        existing_hashes.setdefault(rec["content_hash"], rec["document_id"])
        if rec["source_type"] == "pdf":
            existing_pdf_sha.add((rec.get("metadata", {}).get("file_name"), rec.get("parent_document_id")))
    page_links_to = defaultdict(list)
    for r in kept_recs:
        for l in r["links"]:
            page_links_to[Path(l["url"].split("?")[0]).name.lower()].append((r["document_id"], l["url"], l["text"]))
    if pdfs:
        from src.pdf.extract import process_pdf
        pdf_cfg = settings()["pdf"]
        for p in pdfs:
            doc_rec, pg_list = process_pdf(p, pdf_cfg, SOURCE_CFG["source_id"])
            name = p.name.lower()
            url = footer_urls.get(name) or (page_links_to[name][0][1] if page_links_to.get(name) else None)
            linking_pages = sorted({d for d, _, _ in page_links_to.get(name, [])})
            ids = []
            for pgd in pg_list:
                rec = canonicalize_pdf_page(pgd, doc_rec, {"source_id": SOURCE_CFG["source_id"], "source_name": "RVCE website PDF"})
                rec["source_url"] = url
                rec["related_document_ids"] = linking_pages
                rec["metadata"].update({
                    "from_website": True, "source_domain": "rvce.edu.in" if url else None,
                    "source_url_status": "recovered_from_page_link" if url else "unavailable",
                    "original_file_path": str(p.relative_to(ROOT)), "original_file_sha256": doc_rec["sha256"],
                    "extraction_timestamp": utc_now(),
                })
                pdf_records.append(rec)
                ids.append(rec["document_id"])
            pdf_summary.append({
                "file": str(p.relative_to(ROOT)), "sha256": doc_rec["sha256"], "bytes": doc_rec["bytes"],
                "pages": doc_rec.get("page_count"), "status": doc_rec.get("status"), "errors": doc_rec.get("errors"),
                "source_url": url, "linking_page_doc_ids": linking_pages, "document_ids": ids,
            })
            for r in kept_recs:
                if r["document_id"] in linking_pages:
                    r.setdefault("related_pdf_ids", []).extend(ids)
    for r in kept_recs:
        r["related_document_ids"] = sorted(set(r.get("related_pdf_ids", [])))

    # ---- overlap with existing corpus (exact hash + sampled shingle containment)
    log("computing overlap against existing canonical corpus ...")
    idx = defaultdict(set)
    meta_existing = {}
    for rec in read_jsonl(CANON):
        if rec["source_type"] in ("rvce_website",):
            continue
        meta_existing[rec["document_id"]] = rec["source_type"]
        words = re.findall(r"\w+", rec["content"].lower())
        for k in range(0, max(0, len(words) - 5)):
            h = hash(" ".join(words[k:k + 6]))
            if h % 8 == 0:
                idx[h].add(rec["document_id"])
    overlap_summary = Counter()
    for r in kept_recs + []:
        words = re.findall(r"\w+", r["body_clean"].lower())
        hs = {hash(" ".join(words[k:k + 6])) for k in range(0, max(0, len(words) - 5))}
        hs = {h for h in hs if h % 8 == 0}
        hits = Counter()
        for h in hs:
            for d in idx.get(h, ()):
                hits[d] += 1
        ov = []
        for d, n in hits.most_common(5):
            cont = n / max(len(hs), 1)
            if cont >= 0.3:
                ov.append({"document_id": d, "source_type": meta_existing[d], "containment": round(cont, 3)})
                overlap_summary[meta_existing[d]] += 1
        r["extra"]["overlaps_existing_documents"] = ov
        r["extra"]["exact_hash_match_existing"] = existing_hashes.get(sha256_text(r["content"]))

    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)
    (EXTRACT_DIR / "pages.jsonl").write_text(
        "\n".join(json.dumps({k: v for k, v in r.items() if k not in ("body", "links")}, ensure_ascii=False) for r in kept_recs) + "\n",
        encoding="utf-8")
    (EXTRACT_DIR / "pdf_records.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in pdf_records) + ("\n" if pdf_records else ""), encoding="utf-8")

    st = load_state()
    st["extract"] = {
        "finished_at": utc_now(), "elapsed_s": round(time.time() - t0, 1), "source_dir": str(src.relative_to(ROOT)),
        "files_total": len(files), "by_extension": dict(by_ext), "mhtml_files": len(mhtml), "html_files": len(html_plain),
        "pdf_files": len(pdfs), "other_files": [str(p.name) for p in other],
        "domains": dict(Counter((r["domain"] or "unknown") for r in recs)),
        "pages_extracted_ok": len(pages), "pages_empty_skipped": skipped, "extraction_failures": failures,
        "unique_urls": len(by_url), "duplicate_log": dup_log,
        "exact_duplicates": sum(1 for d in dup_log if d["kind"] == "exact_duplicate"),
        "near_duplicates_same_url": sum(1 for d in dup_log if d["kind"] == "near_duplicate_same_url"),
        "url_variant_conflicts": sum(1 for d in dup_log if d["kind"] == "url_variant_conflict"),
        "cross_url_duplicates": cross, "records_after_dedup": len(kept_recs),
        "boilerplate_lines_learned": len(learned), "boilerplate_lines_removed_total": sum(r["boilerplate_lines_removed"] for r in pages),
        "tables_extracted": sum(r["table_count"] for r in kept_recs),
        "pages_with_zero_counter_flag": sum(1 for r in kept_recs if "dynamic_counters_rendered_as_zero" in r["flags"]),
        "content_chars_total": sum(len(r["content"]) for r in kept_recs),
        "category_counts": dict(Counter(r["category"] for r in kept_recs)),
        "department_counts": dict(Counter((r["department_name"] or "(none)") for r in kept_recs)),
        "pdf_summary": pdf_summary, "pdf_page_records": len(pdf_records),
        "overlap_with_existing_by_source_type": dict(overlap_summary),
        "pages_with_overlap": sum(1 for r in kept_recs if r["extra"]["overlaps_existing_documents"]),
        "pages_exact_hash_match_existing": sum(1 for r in kept_recs if r["extra"]["exact_hash_match_existing"]),
    }
    save_state(st)
    log("extract done:", {k: st["extract"][k] for k in ("pages_extracted_ok", "unique_urls", "records_after_dedup", "pdf_page_records", "exact_duplicates", "url_variant_conflicts")})
    return st["extract"]


# ------------------------------------------------------------------------------------ canonical
def stage_canonical() -> dict:
    pages = [json.loads(l) for l in open(EXTRACT_DIR / "pages.jsonl", encoding="utf-8") if l.strip()]
    pdf_recs = [json.loads(l) for l in open(EXTRACT_DIR / "pdf_records.jsonl", encoding="utf-8") if l.strip()]
    before = count_lines(CANON)
    if not CANON_BACKUP.exists():
        CANON_BACKUP.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CANON, CANON_BACKUP)
    existing = {r["document_id"] for r in read_jsonl(CANON)}
    new_recs, invalid, already = [], [], 0
    for pg in pages:
        pg["related_document_ids"] = pg.get("related_document_ids", [])
        rec = canonicalize_website_page(pg, SOURCE_CFG)
        ok, errs = validate_canonical_record(rec)
        if not ok:
            invalid.append({"document_id": rec["document_id"], "errors": errs})
            continue
        (already := already + 1) if rec["document_id"] in existing else new_recs.append(rec)
    for rec in pdf_recs:
        ok, errs = validate_canonical_record(rec)
        if not ok:
            invalid.append({"document_id": rec["document_id"], "errors": errs})
            continue
        (already := already + 1) if rec["document_id"] in existing else new_recs.append(rec)
    with open(CANON, "a", encoding="utf-8") as f:
        for r in new_recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    after = count_lines(CANON)
    st = load_state()
    st["canonical"] = {
        "finished_at": utc_now(), "before": before, "after": after, "new_records_added": len(new_recs),
        "already_present_skipped": already, "invalid": invalid, "backup_path": str(CANON_BACKUP.relative_to(ROOT)),
        "new_website_records": sum(1 for r in new_recs if r["source_type"] == "rvce_website"),
        "new_pdf_page_records": sum(1 for r in new_recs if r["source_type"] == "pdf"),
        "new_document_ids": [r["document_id"] for r in new_recs],
    }
    save_state(st)
    log("canonical:", {k: st["canonical"][k] for k in ("before", "after", "new_records_added", "already_present_skipped")})
    return st["canonical"]


# ------------------------------------------------------------------------------------ chunk
def stage_chunk() -> dict:
    from src.chunking.structure_chunker import StructureAwareChunker
    from src.context.budget import TokenizerManager

    st = load_state()
    new_ids = set(st["canonical"]["new_document_ids"])
    before = count_lines(CHUNKS)
    if not CHUNKS_BACKUP.exists():
        CHUNKS_BACKUP.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CHUNKS, CHUNKS_BACKUP)
    existing_chunk_ids = set()
    with open(CHUNKS, "r", encoding="utf-8") as f:
        for ln in f:
            if ln.strip():
                m = re.search(r'"chunk_id":\s*"([^"]+)"', ln[:400])
                existing_chunk_ids.add(m.group(1) if m else json.loads(ln)["chunk_id"])
    chunker = StructureAwareChunker(target_chunk_tokens=450, max_chunk_tokens=600, overlap_tokens=60,
                                    tokenizer=TokenizerManager(preferred_tokenizer="cl100k_base"))
    new_chunks, per_doc = [], {}
    for rec in read_jsonl(CANON):
        if rec["document_id"] not in new_ids:
            continue
        chs = chunker.chunk_document(rec)
        per_doc[rec["document_id"]] = len(chs)
        for c in chs:
            if c["chunk_id"] not in existing_chunk_ids:
                new_chunks.append(c)
    with open(CHUNKS, "a", encoding="utf-8") as f:
        for c in new_chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    after = count_lines(CHUNKS)
    toks = [c["token_count"] for c in new_chunks]
    st["chunk"] = {
        "finished_at": utc_now(), "before": before, "after": after, "new_chunks_appended": len(new_chunks),
        "documents_chunked": len(per_doc), "chunks_per_doc_max": max(per_doc.values()) if per_doc else 0,
        "token_min": min(toks) if toks else 0, "token_max": max(toks) if toks else 0,
        "token_mean": round(sum(toks) / len(toks), 1) if toks else 0,
        "chunks_under_40_tokens": sum(1 for t in toks if t < 40), "chunks_over_600_tokens": sum(1 for t in toks if t > 600),
        "tokenizer": "tiktoken cl100k_base (encoding-specific count, not a universal model token count)",
        "by_source_type": dict(Counter(c["source_type"] for c in new_chunks)),
        "new_chunk_ids": [c["chunk_id"] for c in new_chunks],
        "docs_without_chunks": sorted(new_ids - set(per_doc)),
    }
    save_state(st)
    log("chunk:", {k: st["chunk"][k] for k in ("before", "after", "new_chunks_appended", "token_min", "token_max", "token_mean", "chunks_under_40_tokens", "chunks_over_600_tokens")})
    return st["chunk"]


# ------------------------------------------------------------------------------------ index
def stage_index() -> dict:
    from src.embeddings.cache import EmbeddingCache
    from src.embeddings.embedder import EmbeddingEngine
    from src.embeddings.vector_store import QdrantVectorStore, deterministic_uuid

    st = load_state()
    new_chunk_ids = set(st["chunk"]["new_chunk_ids"])
    chunks = [c for c in read_jsonl(CHUNKS) if c["chunk_id"] in new_chunk_ids]
    cache = EmbeddingCache()
    cache_before = cache.count()
    vs = QdrantVectorStore()
    q_before = vs.count()
    embedder = EmbeddingEngine(cache=cache)
    # incremental: only chunks whose deterministic point id is not yet in Qdrant
    ids = [deterministic_uuid(c["chunk_id"]) for c in chunks]
    present = set()
    for i in range(0, len(ids), 200):
        for p in vs.client.retrieve(vs.collection_name, ids=ids[i:i + 200], with_payload=False, with_vectors=False):
            present.add(str(p.id))
    todo = [c for c, pid in zip(chunks, ids) if pid not in present]
    log(f"index: {len(chunks)} candidate chunks, {len(present)} already in Qdrant, {len(todo)} to upsert")
    failed = []
    vectors, stats = {}, {}
    if todo:
        try:
            vectors, stats = embedder.embed_chunks(todo)
        except Exception as e:  # noqa: BLE001
            failed.append({"stage": "embed", "error": repr(e)})
    upsert = vs.upsert_chunks([c for c in todo if c["chunk_id"] in vectors], vectors) if vectors else {}
    q_after = vs.count()
    cache_after = cache.count()

    # verify retrievability: every new chunk must be fetchable and must find itself via vector search
    all_vecs, _ = embedder.embed_chunks(chunks)  # all cached now -> no recomputation
    fetchable, self_hit_top1, self_hit_top3, bad = 0, 0, 0, []
    for c, pid in zip(chunks, ids):
        got = vs.client.retrieve(vs.collection_name, ids=[pid], with_payload=True, with_vectors=True)
        if not got:
            bad.append({"chunk_id": c["chunk_id"], "problem": "missing_point"})
            continue
        fetchable += 1
        pl = got[0].payload or {}
        vec = got[0].vector
        problems = []
        if len(vec) != 384 or any(v != v for v in vec):
            problems.append("invalid_vector")
        for key in ("source_url", "source_type", "document_id", "title"):
            if key not in pl:
                problems.append("payload_missing_" + key)
        if c["source_type"] == "rvce_website" and not pl.get("source_url"):
            problems.append("website_chunk_without_url")
        if problems:
            bad.append({"chunk_id": c["chunk_id"], "problem": problems})
        res = vs.client.query_points(vs.collection_name, query=all_vecs[c["chunk_id"]], limit=3, with_payload=["chunk_id"])
        top = [p.payload["chunk_id"] for p in res.points]
        self_hit_top1 += int(bool(top) and top[0] == c["chunk_id"])
        self_hit_top3 += int(c["chunk_id"] in top)
    vs.close()
    st["index"] = {
        "finished_at": utc_now(), "candidate_chunks": len(chunks), "already_in_qdrant": len(present),
        "chunks_embedded_request": len(todo), "embed_stats": stats, "new_embeddings_computed": stats.get("newly_computed", 0),
        "cache_hits": stats.get("cache_hits", 0), "cache_entries_before": cache_before, "cache_entries_after": cache_after,
        "qdrant_points_before": q_before, "qdrant_points_after": q_after, "points_upserted": upsert.get("points_upserted_in_run", 0),
        "failed": failed, "verify_fetchable": fetchable, "verify_self_hit_top1": self_hit_top1,
        "verify_self_hit_top3": self_hit_top3, "verify_problems": bad[:50], "verify_problem_count": len(bad),
    }
    save_state(st)
    log("index:", {k: st["index"][k] for k in ("qdrant_points_before", "qdrant_points_after", "points_upserted", "new_embeddings_computed", "cache_hits", "verify_fetchable", "verify_self_hit_top1", "verify_problem_count")})
    return st["index"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stages", default="extract,canonical,chunk,index")
    ap.add_argument("--src", default="website pages")
    a = ap.parse_args()
    stages = a.stages.split(",")
    st = load_state()
    if "before" not in st:
        st["before"] = {"canonical_records": count_lines(CANON), "chunks": count_lines(CHUNKS)}
        try:
            from src.embeddings.cache import EmbeddingCache
            st["before"]["embedding_cache_entries"] = EmbeddingCache().count()
        except Exception as e:  # noqa: BLE001
            st["before"]["embedding_cache_entries"] = f"error: {e!r}"
        st["before"]["bm25_indexed_chunks"] = st["before"]["chunks"]
        st["before"]["captured_at"] = utc_now()
        save_state(st)
    if "extract" in stages:
        stage_extract(ROOT / a.src)
    if "canonical" in stages:
        stage_canonical()
    if "chunk" in stages:
        stage_chunk()
    if "index" in stages:
        stage_index()


if __name__ == "__main__":
    main()
