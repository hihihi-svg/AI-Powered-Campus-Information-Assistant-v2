"""Reproducible DVC Pipeline Stage: Normalization

Cleans and normalizes extracted source records into the canonical knowledge base.
Reads parameters from params.yaml and configurations from settings/sources.yaml.
"""

import sys
import json
import yaml
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.common import read_jsonl, write_jsonl, settings, sources
from src.normalization.canonical import (
    canonicalize_placement_offer,
    canonicalize_lmpp_company,
    canonicalize_pdf_page,
    canonicalize_website_page,
    canonicalize_email,
    canonicalize_email_attachment,
    validate_canonical_record,
)
from src.cleaning.text import clean_text


def load_params():
    params_file = ROOT / "params.yaml"
    if params_file.exists():
        with open(params_file, "r", encoding="utf-8") as f:
            return yaml.safe_load(f).get("normalize", {})
    return {}


def run_normalization():
    params = load_params()
    min_len = params.get("min_text_length", 20)
    
    cfg = settings()
    src_cfg = sources()
    ext_dir = ROOT / cfg["paths"]["extracted"]
    canon_dir = ROOT / cfg["paths"]["canonical"]
    canon_dir.mkdir(parents=True, exist_ok=True)
    out_file = canon_dir / "campus_knowledge.jsonl"

    canonical_records = []
    seen_ids = set()

    # 1. Placement offers
    offers_path = ext_dir / "placement_offers.jsonl"
    if offers_path.exists():
        c_pl = src_cfg["rvce_placements_2027"]
        for item in read_jsonl(offers_path):
            rec = canonicalize_placement_offer(item, c_pl)
            if rec and rec["document_id"] not in seen_ids:
                seen_ids.add(rec["document_id"])
                canonical_records.append(rec)

    # 2. LMPP companies
    lmpp_path = ext_dir / "lmpp_companies.jsonl"
    if lmpp_path.exists():
        c_lm = src_cfg["lmpp"]
        for item in read_jsonl(lmpp_path):
            rec = canonicalize_lmpp_company(item, c_lm)
            if rec and rec["document_id"] not in seen_ids:
                seen_ids.add(rec["document_id"])
                canonical_records.append(rec)

    # 3. PDF pages
    pdf_path = ext_dir / "pdf_pages.jsonl"
    pdf_docs_file = ext_dir / "pdf_documents.jsonl"
    pdf_docs = {}
    if pdf_docs_file.exists():
        pdf_docs = {d.get("sha256") or d.get("doc_sha256"): d for d in read_jsonl(pdf_docs_file)}
    if pdf_path.exists():
        c_pdf = src_cfg["pdfs"]
        for item in read_jsonl(pdf_path):
            doc_rec = pdf_docs.get(item.get("doc_sha256"), {})
            rec = canonicalize_pdf_page(item, doc_rec, c_pdf)
            if rec and rec["document_id"] not in seen_ids:
                seen_ids.add(rec["document_id"])
                canonical_records.append(rec)

    # 4. RVCE Website pages
    web_path = ext_dir / "rvce_website" / "pages.jsonl"
    src_rvce = {"source_id": "src_rvce_web", "source_name": "RVCE Official Website (saved pages)"}
    if web_path.exists():
        for item in read_jsonl(web_path):
            item["related_document_ids"] = item.get("related_document_ids", [])
            rec = canonicalize_website_page(item, src_rvce)
            if rec and rec["document_id"] not in seen_ids:
                seen_ids.add(rec["document_id"])
                canonical_records.append(rec)

    # 5. RVCE Website PDF records
    web_pdf_path = ext_dir / "rvce_website" / "pdf_records.jsonl"
    if web_pdf_path.exists():
        for item in read_jsonl(web_pdf_path):
            doc_id = item.get("document_id")
            if doc_id and doc_id not in seen_ids:
                seen_ids.add(doc_id)
                canonical_records.append(item)

    # 6. Emails
    emails_path = ext_dir / "emails.jsonl"
    email_by_id = {}
    if emails_path.exists():
        c_em = src_cfg["email"]
        raw_emails = list(read_jsonl(emails_path))
        email_by_id = {e["record_id"]: e for e in raw_emails}
        for item in raw_emails:
            rec = canonicalize_email(item, c_em)
            if rec and rec["document_id"] not in seen_ids:
                seen_ids.add(rec["document_id"])
                canonical_records.append(rec)

    # 7. Email Attachments
    att_path = ext_dir / "email_attachments.jsonl"
    if att_path.exists():
        c_em = src_cfg["email"]
        for item in read_jsonl(att_path):
            parent_email = email_by_id.get(item.get("email_record_id"))
            rec = canonicalize_email_attachment(item, parent_email, c_em)
            if rec and rec["document_id"] not in seen_ids:
                seen_ids.add(rec["document_id"])
                canonical_records.append(rec)

    # Filter out empty or trivially short records
    final_records = [r for r in canonical_records if len(r.get("content", r.get("text", "")).strip()) >= min_len]
    print(f"[DVC normalize] Collected {len(final_records)} canonical documents across {len(seen_ids)} unique IDs.")
    
    write_jsonl(out_file, final_records)
    print(f"[DVC normalize] Written to {out_file} ({out_file.stat().st_size / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    run_normalization()
