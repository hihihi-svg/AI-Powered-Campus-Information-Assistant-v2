"""Independent validation of Notebook 01 outputs. These tests re-derive facts from the raw inputs and compare with stored outputs;
they do not rely on notebook execution status. Pending sources are skipped explicitly (never reported as passed)."""
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from src.common import ROOT, read_json, read_jsonl, sha256_bytes, sha256_file, settings, sources

EXT = ROOT / "data" / "extracted"
S, SRC = settings(), sources()


def lines(p):
    return sum(1 for _ in read_jsonl(p))


def need(p):
    if not p.exists():
        pytest.skip(f"{p.name} not produced (source pending/blocked) - SKIPPED, not passed")


def test_registry_has_all_five_sources():
    reg = read_json(EXT / "source_registry.json")
    assert {r["key"] for r in reg} == set(SRC)
    assert len({r["source_id"] for r in reg}) == len(reg)


def test_report_totals_match_files():
    rep = read_json(ROOT / "data/reports/ingestion_report.json")
    t = rep["totals"]
    if (EXT / "emails.jsonl").exists():
        assert t["emails_processed"] == lines(EXT / "emails.jsonl")
        assert t["attachments_extracted"] == lines(EXT / "email_attachments.jsonl")
    if (EXT / "pdf_pages.jsonl").exists():
        assert t["pdf_pages_processed"] == lines(EXT / "pdf_pages.jsonl")
    assert t["placement_offers"] == (lines(EXT / "placement_offers.jsonl") if (EXT / "placement_offers.jsonl").exists() else 0)
    assert t["lmpp_company_records"] == (lines(EXT / "lmpp_companies.jsonl") if (EXT / "lmpp_companies.jsonl").exists() else 0)


def test_limitations_are_recorded_for_unavailable_sources():
    rep = read_json(ROOT / "data/reports/ingestion_report.json")
    web = rep["sources"]["website"]
    if web["status"] != "EXTRACTED":
        assert web["limitations"], "website not extracted but no limitation recorded"
    assert any("experiences" in str(l.get("endpoint")) for l in rep["limitations"]), "login-gated LMPP endpoint not recorded"


# ---------------- PDFs
def test_pdf_page_coverage_independent():
    import fitz
    need(EXT / "pdf_pages.jsonl")
    pdfs = sorted((ROOT / SRC["pdfs"]["dir"]).glob("*.pdf"))
    assert pdfs
    pages = list(read_jsonl(EXT / "pdf_pages.jsonl"))
    by = {}
    for r in pages:
        by.setdefault(r["file_name"], []).append(r)
    docs = {d["file_name"]: d for d in read_jsonl(EXT / "pdf_documents.jsonl")}
    assert set(by) == {p.name for p in pdfs} == set(docs), "document set mismatch"
    for p in pdfs:
        with fitz.open(p) as d:
            n = d.page_count
        nums = sorted(r["page_number"] for r in by[p.name])
        assert nums == list(range(1, n + 1)), f"{p.name}: page coverage {len(nums)} != {n}"
        assert docs[p.name]["sha256"] == sha256_file(p)


def test_pdf_no_silent_skips():
    need(EXT / "pdf_pages.jsonl")
    fail = {(f["file"], f["page"]) for f in read_json(EXT / "pdf_failure_report.json")}
    for r in read_jsonl(EXT / "pdf_pages.jsonl"):
        assert r["status"] in {"OK", "EMPTY", "FAILED", "LOW_QUALITY"}
        if r["status"] == "OK":
            assert len(r["text"].strip()) > 0
        else:
            assert (r["file_name"], r["page_number"]) in fail, "problem page missing from failure report"


def test_pdf_ocr_used_only_where_needed_and_recorded():
    need(EXT / "pdf_pages.jsonl")
    for r in read_jsonl(EXT / "pdf_pages.jsonl"):
        if r["text_source"] in ("ocr", "native+ocr"):
            assert r["ocr_attempted"] and r["ocr_text"]


# ---------------- LMPP
def test_lmpp_records_match_raw_api():
    need(EXT / "lmpp_companies.jsonl")
    raw = json.loads((ROOT / "data/raw/web/lmpp/api_companies.json").read_text(encoding="utf-8"))
    recs = list(read_jsonl(EXT / "lmpp_companies.jsonl"))
    assert len(recs) == len(raw)
    assert {r["company_id"] for r in recs} == {c["_id"] for c in raw}
    assert all(r["source_authority"] == "third_party" for r in recs)


# ---------------- Placement offers
def test_placement_offers_preserved_individually():
    need(EXT / "placement_offers.jsonl")
    rows = []
    for f in sorted((ROOT / "data/raw/web/placements2027").glob("placement_offers_v*_*.json")):
        rows += json.loads(f.read_text(encoding="utf-8"))
    recs = list(read_jsonl(EXT / "placement_offers.jsonl"))
    assert len(recs) == len(rows) > 0, "offers differ from raw API payloads"
    assert [r["fields"] for r in recs] == rows, "offer fields changed relative to raw payload"
    man = read_json(EXT / "manifests/placements_manifest.json")
    if man.get("source_reported_total") is not None:
        assert len(recs) == man["source_reported_total"], "count differs from site's own reported total"
    allowed = set("id branch batch status company gender ctc_lpa base_lpa stipend_kpm offer_type dream_category location".split())
    for r in recs:
        assert set(r["fields"]) <= allowed
    assert len({r["record_id"] for r in recs}) == len(recs)


# ---------------- Email
def _mbox():
    m = read_json(EXT / "manifests/email_manifest.json")
    return ROOT / m["mbox"]["path"], m


def test_mbox_unchanged_and_hash_recorded():
    need(EXT / "emails.jsonl")
    p, m = _mbox()
    assert sha256_file(p) == m["mbox"]["sha256_before"] == m["mbox"]["sha256_after"]


def test_email_count_matches_independent_scan():
    need(EXT / "emails.jsonl")
    p, m = _mbox()
    pat = re.compile(rb"(?:^|\n)From \d+@xxx \w{3} \w{3} +\d+ \d\d:\d\d:\d\d [+-]?\d* ?\d{4}")
    n, tail = 0, b""
    with open(p, "rb") as f:
        while True:
            b = f.read(1 << 24)
            if not b:
                break
            buf = tail + b
            n += len(pat.findall(buf[:-200]))
            tail = buf[-200:]
        n += len(pat.findall(tail))
    emails = lines(EXT / "emails.jsonl")
    assert emails == m["message_count"] + 0
    assert emails == n + len(m["parse_failures"]) * 0, f"parsed {emails} vs independent separator count {n}"


def test_email_records_trace_back_to_raw_bytes():
    need(EXT / "emails.jsonl")
    p, _ = _mbox()
    recs = list(read_jsonl(EXT / "emails.jsonl"))
    sample = recs[:100] + recs[-50:]
    with open(p, "rb") as f:
        for r in sample:
            f.seek(r["mbox_offset"])
            blob = f.read(r["raw_bytes"] + 400)
            first_nl = blob.index(b"\n") + 1
            assert sha256_bytes(blob[first_nl:first_nl + r["raw_bytes"]]) == r["raw_sha256"] or \
                sha256_bytes(blob[:r["raw_bytes"]]) == r["raw_sha256"]


def test_email_attachment_relationships():
    need(EXT / "emails.jsonl")
    emails = {e["record_id"]: e for e in read_jsonl(EXT / "emails.jsonl")}
    atts = {a["attachment_id"]: a for a in read_jsonl(EXT / "email_attachments.jsonl")}
    assert len(emails) == lines(EXT / "emails.jsonl"), "duplicate email record ids"
    assert len(atts) == lines(EXT / "email_attachments.jsonl"), "duplicate attachment ids"
    for a in atts.values():
        assert a["email_record_id"] in emails
        assert a["attachment_id"] in emails[a["email_record_id"]]["attachment_ids"]
        if a["saved_path"]:
            fp = ROOT / a["saved_path"]
            assert fp.exists() and fp.stat().st_size == a["size_bytes"]
            assert sha256_file(fp) == a["sha256"]
    for e in emails.values():
        for aid in e["attachment_ids"]:
            assert aid in atts


def test_email_threads_consistent():
    need(EXT / "emails.jsonl")
    emails = {e["record_id"]: e for e in read_jsonl(EXT / "emails.jsonl")}
    threads = read_json(EXT / "email_threads.json")
    assert sum(t["size"] for t in threads.values()) == len(emails)
    for tid, t in threads.items():
        for rid in t["message_record_ids"]:
            assert emails[rid]["thread_id"] == tid
    for e in emails.values():
        for parent in e["parent_message_record_ids"]:
            assert emails[parent]["thread_id"] == e["thread_id"], "reply not in same thread as parent"
    gm = {}
    for e in emails.values():
        if e.get("gmail_thread_id"):
            gm.setdefault(e["gmail_thread_id"], set()).add(e["thread_id"])
    assert all(len(v) == 1 for v in gm.values()), "one Gmail thread split across reconstructed threads"


def test_email_messages_not_flattened():
    need(EXT / "emails.jsonl")
    ids = [e["record_id"] for e in read_jsonl(EXT / "emails.jsonl")]
    assert len(ids) == len(set(ids))


def test_private_data_is_gitignored():
    gi = (ROOT / ".gitignore").read_text()
    for pat in ("*.mbox", "data/raw/email/", "data/extracted/email"):
        assert pat in gi
