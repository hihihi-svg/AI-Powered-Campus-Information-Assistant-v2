"""Canonical Document Construction and Unified Schema.
Unified Schema:
- document_id: str
- source_id: str
- source_type: str ('website' | 'website_third_party' | 'placement_offers' | 'pdf' | 'email' | 'email_attachment')
- source_name: str
- source_url: str | None
- source_authority: str ('official' | 'third_party' | 'third_party_student_maintained' | 'official_supplied' | 'private_correspondence')
- title: str
- content: str (cleaned, normalized text)
- created_at: str | None (ISO 8601 UTC)
- updated_at: str | None (ISO 8601 UTC)
- academic_year: str | None
- placement_year: int | None
- department: str | None
- category: str
- subcategory: str | None
- parent_document_id: str | None
- related_document_ids: list[str]
- email_thread_id: str | None
- attachment_ids: list[str]
- page_number: int | None
- extraction_method: str
- metadata: dict
- content_hash: str (SHA-256 of cleaned content)
"""
from __future__ import annotations

import re
from typing import Any
from src.common import sha256_text, utc_now
from src.cleaning.text import clean_text, split_quoted, html_to_text
from src.normalization.metadata import (
    normalize_date,
    normalize_academic_year,
    normalize_placement_year,
    normalize_department,
    normalize_company_name
)

REQUIRED_FIELDS = [
    "document_id",
    "source_id",
    "source_type",
    "source_name",
    "source_url",
    "source_authority",
    "title",
    "content",
    "created_at",
    "updated_at",
    "academic_year",
    "placement_year",
    "department",
    "category",
    "subcategory",
    "parent_document_id",
    "related_document_ids",
    "email_thread_id",
    "attachment_ids",
    "page_number",
    "extraction_method",
    "metadata",
    "content_hash"
]

def validate_canonical_record(record: dict[str, Any]) -> tuple[bool, list[str]]:
    errors = []
    for f in REQUIRED_FIELDS:
        if f not in record:
            errors.append(f"Missing required field: {f}")
    if not record.get("document_id"):
        errors.append("document_id is empty")
    if not record.get("source_id"):
        errors.append("source_id is empty")
    if not record.get("content_hash"):
        errors.append("content_hash is empty")
    return len(errors) == 0, errors

def canonicalize_placement_offer(offer: dict, source_cfg: dict) -> dict:
    f = offer["fields"]
    doc_id = f"doc_offer_{f['id']}"
    comp_norm = normalize_company_name(f.get("company"))
    dept_norm = normalize_department(f.get("branch"))
    batch = f.get("batch")
    
    # Formulate a clear, clean representation
    ctc = f.get("ctc_lpa")
    base = f.get("base_lpa")
    stipend = f.get("stipend_kpm")
    lines = [
        f"Placement Offer Record — {comp_norm}",
        f"Company: {comp_norm}",
        f"Branch: {dept_norm} ({f.get('branch')})",
        f"Batch / Placement Year: {batch}",
        f"Status: {f.get('status')}",
        f"Offer Type: {f.get('offer_type')}",
        f"Category: {f.get('dream_category')}",
        f"CTC (LPA): {ctc if ctc is not None else 'N/A'}",
        f"Base Salary (LPA): {base if base is not None else 'N/A'}",
        f"Internship Stipend (kpm): {stipend if stipend is not None else 'N/A'}",
        f"Gender: {f.get('gender')}",
        f"Location: {f.get('location')}"
    ]
    content = clean_text("\n".join(lines))
    
    return {
        "document_id": doc_id,
        "source_id": source_cfg.get("source_id", "src_rvce_placements_2027"),
        "source_type": "placement_offers",
        "source_name": source_cfg.get("source_name", "RVCE Placements 2027"),
        "source_url": offer.get("source_url", "https://rvce-placements-2027.pages.dev/offers"),
        "source_authority": offer.get("source_authority", "third_party_student_maintained"),
        "title": f"Placement Offer: {comp_norm} - {f.get('branch')} ({f.get('offer_type')})",
        "content": content,
        "created_at": normalize_date(offer.get("extracted_at")),
        "updated_at": normalize_date(offer.get("extracted_at")),
        "academic_year": f"{batch-1}-{batch}" if batch else None,
        "placement_year": batch,
        "department": dept_norm,
        "category": "placements",
        "subcategory": "placement_offer",
        "parent_document_id": None,
        "related_document_ids": [],
        "email_thread_id": None,
        "attachment_ids": [],
        "page_number": None,
        "extraction_method": "supabase_rest_api",
        "metadata": {
            "offer_id": f["id"],
            "raw_company": f.get("company"),
            "company_normalized": comp_norm,
            "raw_branch": f.get("branch"),
            "department_normalized": dept_norm,
            "ctc_lpa": ctc,
            "base_lpa": base,
            "stipend_kpm": stipend,
            "offer_type": f.get("offer_type"),
            "dream_category": f.get("dream_category"),
            "status": f.get("status"),
            "gender": f.get("gender"),
            "location": f.get("location")
        },
        "content_hash": sha256_text(content)
    }

def canonicalize_lmpp_company(rec: dict, source_cfg: dict) -> dict:
    raw = rec["raw"]
    cid = rec["company_id"]
    visit_id = raw.get("placementCompanyVisitId") or cid
    doc_id = f"doc_lmpp_{visit_id}"
    comp_norm = normalize_company_name(raw.get("name"))
    cluster_norm = normalize_department(raw.get("cluster"))
    year = raw.get("placementVisitYear") or 2026
    
    content = clean_text(rec["text"])
    
    return {
        "document_id": doc_id,
        "source_id": source_cfg.get("source_id", "src_lmpp"),
        "source_type": "website_third_party",
        "source_name": source_cfg.get("source_name", "Last Minute Placement Prep"),
        "source_url": f"https://www.lastminuteplacementprep.in/",
        "source_authority": "third_party",
        "title": f"Placement Preparation & Company Profile: {comp_norm}",
        "content": content,
        "created_at": normalize_date(raw.get("createdAt")) or normalize_date(rec.get("extracted_at")),
        "updated_at": normalize_date(raw.get("updatedAt")) or normalize_date(rec.get("extracted_at")),
        "academic_year": f"{year-1}-{year}" if year else None,
        "placement_year": normalize_placement_year(year),
        "department": cluster_norm,
        "category": "placement_prep",
        "subcategory": "company_profile",
        "parent_document_id": None,
        "related_document_ids": [],
        "email_thread_id": None,
        "attachment_ids": [],
        "page_number": None,
        "extraction_method": "public_json_api",
        "metadata": {
            "company_id": cid,
            "company_name": comp_norm,
            "business_model": raw.get("business_model"),
            "min_cgpa": raw.get("minCgpa"),
            "eligibility": raw.get("eligibility"),
            "focus_tags": raw.get("focusTags", []),
            "total_got_in": raw.get("totalGotIn"),
            "total_ctc_rupees": raw.get("totalCtcRupees"),
            "category": raw.get("category"),
            "date_of_visit": raw.get("date_of_visit")
        },
        "content_hash": sha256_text(content)
    }

def canonicalize_pdf_page(page: dict, doc_rec: dict, source_cfg: dict) -> dict:
    doc_id = f"doc_pdf_{page['record_id']}"
    title = f"{page['file_name']} (Page {page['page_number']})"
    content = clean_text(page["text"])
    
    # Extract academic year if present in filename or text
    ac_year = normalize_academic_year(page["file_name"]) or normalize_academic_year(content[:500])
    
    # Categorization heuristic
    fn_low = page["file_name"].lower()
    if "fee" in fn_low:
        cat = "fees_and_regulations"
        subcat = "fee_circular"
    elif "admission" in fn_low:
        cat = "admissions"
        subcat = "admission_process"
    else:
        cat = "academics"
        subcat = "circular"

    return {
        "document_id": doc_id,
        "source_id": source_cfg.get("source_id", "src_pdfs"),
        "source_type": "pdf",
        "source_name": source_cfg.get("source_name", "RVCE Supplied PDF Documents"),
        "source_url": None,
        "source_authority": "official_supplied",
        "title": title,
        "content": content,
        "created_at": normalize_date(page.get("extracted_at")),
        "updated_at": normalize_date(page.get("extracted_at")),
        "academic_year": ac_year,
        "placement_year": None,
        "department": None,
        "category": cat,
        "subcategory": subcat,
        "parent_document_id": f"pdf_doc_{doc_rec['sha256'][:12]}" if doc_rec else None,
        "related_document_ids": [],
        "email_thread_id": None,
        "attachment_ids": [],
        "page_number": page["page_number"],
        "extraction_method": page.get("text_source", "pdf_extraction"),
        "metadata": {
            "file_name": page["file_name"],
            "page_number": page["page_number"],
            "total_pages": page["page_count"],
            "ocr_attempted": page.get("ocr_attempted", False),
            "ocr_confidence": page.get("ocr_confidence"),
            "table_count": len(page.get("tables", [])),
            "quality": page.get("quality", {})
        },
        "content_hash": sha256_text(content)
    }

def canonicalize_email(email: dict, source_cfg: dict) -> dict:
    doc_id = f"doc_{email['record_id']}"
    raw_body = email.get("body_text") or html_to_text(email.get("body_html", ""))
    
    # Split quoted vs new text
    quoted_parts = split_quoted(raw_body)
    cleaned_body = clean_text(quoted_parts["new_content"])
    
    # Extract sender and recipients
    from_addrs = [f"{a.get('name', '')} <{a.get('email', '')}>".strip() for a in email.get("from", []) if isinstance(a, dict)]
    from_str = ", ".join(from_addrs) if from_addrs else "Unknown"
    
    # Clean subject into single-line string
    clean_subj = " ".join((email.get("subject") or "").split()) or "(No Subject)"
    
    # Check date
    dt_iso = normalize_date(email.get("date_iso") or email.get("date_header"))
    
    # Build text representation
    header_block = f"Subject: {clean_subj}\nFrom: {from_str}\nDate: {dt_iso or email.get('date_header')}"
    if email.get("attachment_ids"):
        header_block += f"\nAttachments: {len(email['attachment_ids'])} file(s)"
    full_content = f"{header_block}\n\n{cleaned_body}"
    
    # Academic year extraction heuristic
    ac_year = normalize_academic_year(clean_subj) or normalize_academic_year(cleaned_body[:300])

    return {
        "document_id": doc_id,
        "source_id": source_cfg.get("source_id", "src_email"),
        "source_type": "email",
        "source_name": source_cfg.get("source_name", "Gmail Takeout MBOX"),
        "source_url": None,
        "source_authority": "private_correspondence",
        "title": clean_subj,
        "content": full_content,
        "created_at": dt_iso,
        "updated_at": dt_iso,
        "academic_year": ac_year,
        "placement_year": None,
        "department": None,
        "category": "email_communication",
        "subcategory": "student_notice",
        "parent_document_id": email["parent_message_record_ids"][0] if email.get("parent_message_record_ids") else None,
        "related_document_ids": email.get("parent_message_record_ids", []),
        "email_thread_id": email.get("thread_id"),
        "attachment_ids": [f"doc_att_{aid}" for aid in email.get("attachment_ids", [])],
        "page_number": None,
        "extraction_method": "mbox_streaming_parser",
        "metadata": {
            "message_id": email.get("message_id"),
            "gmail_thread_id": email.get("gmail_thread_id"),
            "gmail_labels": email.get("gmail_labels", []),
            "from": email.get("from", []),
            "to": email.get("to", []),
            "thread_position": email.get("thread_position"),
            "thread_size": email.get("thread_size"),
            "has_attachments": bool(email.get("attachment_ids")),
            "quoted_lines_detected": quoted_parts["line_counts"]["quoted"],
            "forwarded_lines_detected": quoted_parts["line_counts"]["forwarded"]
        },
        "content_hash": sha256_text(full_content)
    }

def canonicalize_email_attachment(att: dict, parent_email: dict | None, source_cfg: dict) -> dict:
    doc_id = f"doc_att_{att['attachment_id']}"
    raw_text = att.get("text") or ""
    cleaned_content = clean_text(raw_text)
    if not cleaned_content:
        cleaned_content = f"[Attachment metadata: {att.get('filename')}, MIME: {att.get('mime_type')}, Size: {att.get('size_bytes')} bytes. No extracted text.]"

    return {
        "document_id": doc_id,
        "source_id": source_cfg.get("source_id", "src_email"),
        "source_type": "email_attachment",
        "source_name": source_cfg.get("source_name", "Gmail Takeout MBOX"),
        "source_url": None,
        "source_authority": "private_correspondence",
        "title": f"Attachment: {att.get('filename') or att['attachment_id']}",
        "content": cleaned_content,
        "created_at": normalize_date(parent_email.get("date_iso")) if parent_email else normalize_date(att.get("extracted_at")),
        "updated_at": normalize_date(att.get("extracted_at")),
        "academic_year": None,
        "placement_year": None,
        "department": None,
        "category": "email_attachment",
        "subcategory": att.get("mime_type"),
        "parent_document_id": f"doc_{att['email_record_id']}",
        "related_document_ids": [f"doc_{att['email_record_id']}"],
        "email_thread_id": parent_email.get("thread_id") if parent_email else None,
        "attachment_ids": [],
        "page_number": None,
        "extraction_method": att.get("text_method", "attachment_extractor"),
        "metadata": {
            "attachment_id": att["attachment_id"],
            "parent_email_record_id": att["email_record_id"],
            "filename": att.get("filename"),
            "mime_type": att.get("mime_type"),
            "size_bytes": att.get("size_bytes"),
            "sha256": att.get("sha256"),
            "saved_path": att.get("saved_path"),
            "text_method": att.get("text_method")
        },
        "content_hash": sha256_text(cleaned_content)
    }


# ---------------------------------------------------------------------------------------------
# RVCE official website pages (saved MHTML snapshots) — added for incremental website ingestion
# ---------------------------------------------------------------------------------------------
def canonicalize_website_page(page: dict, source_cfg: dict) -> dict:
    """Build a canonical (23-field) record for one extracted RVCE website page.

    `page` is produced by scripts/ingest_rvce_website.py and carries: document_id, url, domain, title,
    content, department_name, category, subcategory, saved_at, original_file_path, file_sha256,
    page_title, headings, links, table_count, plus provenance/duplicate flags in `extra`.
    """
    content = page["content"]
    return {
        "document_id": page["document_id"],
        "source_id": source_cfg.get("source_id", "src_rvce_web"),
        "source_type": "rvce_website",
        "source_name": source_cfg.get("source_name", "RVCE Official Website (saved pages)"),
        "source_url": page.get("url"),
        "source_authority": "official",
        "title": page["title"],
        "content": content,
        "created_at": normalize_date(page.get("saved_at")),
        "updated_at": normalize_date(page.get("saved_at")),
        "academic_year": page.get("academic_year"),
        "placement_year": None,
        "department": normalize_department(page.get("department_name")) if page.get("department_name") else None,
        "category": page.get("category", "institutional"),
        "subcategory": page.get("subcategory"),
        "parent_document_id": None,
        "related_document_ids": list(page.get("related_document_ids", [])),
        "email_thread_id": None,
        "attachment_ids": [],
        "page_number": None,
        "extraction_method": "mhtml_dom_extraction",
        "metadata": {
            "source_domain": page.get("domain"),
            "page_title": page.get("page_title"),
            "original_file_path": page.get("original_file_path"),
            "original_file_sha256": page.get("file_sha256"),
            "crawl_timestamp": normalize_date(page.get("saved_at")),
            "crawl_timestamp_basis": "MHTML 'Date' header (time the browser saved the page)",
            "extraction_timestamp": utc_now(),
            "content_type": "text/html",
            "source_url_origin": "mhtml Snapshot-Content-Location header",
            "department_code": page.get("department_code"),
            "section": page.get("section"),
            "headings": page.get("headings", [])[:60],
            "table_count": page.get("table_count", 0),
            "linked_documents": page.get("linked_documents", []),
            "duplicate_files": page.get("duplicate_files", []),
            "flags": page.get("flags", []),
            **page.get("extra", {}),
        },
        "content_hash": sha256_text(content),
    }
