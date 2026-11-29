"""Independent validation tests for Notebook 02: Cleaning, Normalization and Canonical KB."""
import json
from pathlib import Path
import pytest
from src.common import ROOT, read_jsonl, read_json, sha256_text
from src.normalization.canonical import REQUIRED_FIELDS, validate_canonical_record

CANON = ROOT / "data" / "canonical" / "campus_knowledge.jsonl"
REPORTS = ROOT / "data" / "reports"
EXT = ROOT / "data" / "extracted"

def need_canon():
    if not CANON.exists():
        pytest.skip("campus_knowledge.jsonl does not exist yet")

def test_canonical_file_exists():
    need_canon()
    assert CANON.exists()
    assert CANON.stat().st_size > 0

def test_record_counts_preserved_exactly():
    need_canon()
    recs = list(read_jsonl(CANON))
    # Count extracted inputs
    n_offers = sum(1 for _ in read_jsonl(EXT / "placement_offers.jsonl")) if (EXT / "placement_offers.jsonl").exists() else 0
    n_lmpp = sum(1 for _ in read_jsonl(EXT / "lmpp_companies.jsonl")) if (EXT / "lmpp_companies.jsonl").exists() else 0
    n_pdf = sum(1 for _ in read_jsonl(EXT / "pdf_pages.jsonl")) if (EXT / "pdf_pages.jsonl").exists() else 0
    n_email = sum(1 for _ in read_jsonl(EXT / "emails.jsonl")) if (EXT / "emails.jsonl").exists() else 0
    n_att = sum(1 for _ in read_jsonl(EXT / "email_attachments.jsonl")) if (EXT / "email_attachments.jsonl").exists() else 0
    n_web = sum(1 for _ in read_jsonl(EXT / "web_pages.jsonl")) if (EXT / "web_pages.jsonl").exists() else 0

    expected_total = n_offers + n_lmpp + n_pdf + n_email + n_att + n_web
    assert len(recs) == expected_total, f"Expected {expected_total} canonical documents, found {len(recs)}"
    assert n_offers == 467
    assert n_lmpp == 392
    assert n_pdf == 61
    assert n_email == 3696
    assert n_att == 2059

def test_all_canonical_records_match_schema():
    need_canon()
    recs = list(read_jsonl(CANON))
    for r in recs:
        valid, errors = validate_canonical_record(r)
        assert valid, f"Record {r.get('document_id')} failed validation: {errors}"
        assert r["content_hash"] == sha256_text(r["content"]), f"Hash mismatch for {r['document_id']}"

def test_placement_offers_individually_preserved():
    need_canon()
    recs = [r for r in read_jsonl(CANON) if r["source_type"] == "placement_offers"]
    assert len(recs) == 467
    doc_ids = {r["document_id"] for r in recs}
    assert len(doc_ids) == 467, "Duplicate document IDs in placement offers"
    for r in recs:
        assert r["category"] == "placements"
        assert r["metadata"]["offer_id"] is not None

def test_email_messages_and_threads_preserved():
    need_canon()
    recs = [r for r in read_jsonl(CANON) if r["source_type"] == "email"]
    assert len(recs) == 3696
    doc_ids = {r["document_id"] for r in recs}
    assert len(doc_ids) == 3696
    for r in recs:
        assert r["email_thread_id"] is not None
        assert "From:" in r["content"]
        assert "Subject:" in r["content"]

def test_email_attachment_links_preserved():
    need_canon()
    recs_all = {r["document_id"]: r for r in read_jsonl(CANON)}
    atts = [r for r in recs_all.values() if r["source_type"] == "email_attachment"]
    assert len(atts) == 2059
    for a in atts:
        parent_id = a["parent_document_id"]
        assert parent_id in recs_all, f"Attachment parent {parent_id} not found in canonical documents"
        assert recs_all[parent_id]["source_type"] == "email"

def test_pdf_pages_preserved():
    need_canon()
    recs = [r for r in read_jsonl(CANON) if r["source_type"] == "pdf"]
    assert len(recs) == 61
    for r in recs:
        assert r["page_number"] is not None
        assert r["page_number"] >= 1
        assert len(r["content"]) > 0

def test_no_destructive_deletion_in_duplicate_detection():
    need_canon()
    dup_rep = read_json(REPORTS / "duplicate_report.json")
    assert dup_rep["total_documents_analyzed"] == 6675
    # Ensure every doc marked as duplicate still exists in the file
    recs = {r["document_id"]: r for r in read_jsonl(CANON)}
    for g in dup_rep["exact_duplicates_sample"]:
        for d in g["doc_ids"]:
            assert d in recs, f"Document {d} was unexpectedly deleted"

def test_conflict_report_generated():
    need_canon()
    conf_rep = read_json(REPORTS / "conflict_report.json")
    assert conf_rep["conflicts_count"] > 0
    types = {c["conflict_type"] for c in conf_rep["conflicts"]}
    assert "fee_circular_extension_supersession" in types or "company_ctc_discrepancy_across_sources" in types

def test_quality_and_validation_reports_exist():
    need_canon()
    for name in ["cleaning_report.json", "duplicate_report.json", "conflict_report.json",
                 "schema_validation_report.json", "record_statistics.json"]:
        p = REPORTS / name
        assert p.exists() and p.stat().st_size > 0
