"""Builds notebooks/02_data_cleaning_and_normalization.ipynb."""
import nbformat as nbf
from pathlib import Path

nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip("\n")))

md("""# Notebook 02 — Data Cleaning, Normalization and Canonical Knowledge Base Construction

This notebook cleans and normalizes all extracted records from Notebook 01:
1. **Text cleaning & artifact removal**: Whitespace normalization, Unicode standardization, web boilerplate filtering, email quote splitting.
2. **Entity & metadata normalization**: Standardize department names, academic years, placement years, dates, and company names.
3. **Strict preservation of granular records**:
   - Preserves all 467 placement offers as distinct individual records.
   - Preserves all 3,696 email messages and their exact thread hierarchy.
   - Preserves all 2,059 attachment relationships and parent links.
   - Preserves all 61 PDF pages and page numbers.
   - Cleans and validates all 392 company profiles.
4. **Duplicate detection without deletion**: Exact-hash & near-duplicate detection. Flags duplicates in metadata without dropping records.
5. **Conflict detection across sources**: Discrepancies in CGPA eligibility, package variations, and fee circular extension dates are logged and preserved.
6. **Canonical knowledge base export**: Writes `data/canonical/campus_knowledge.jsonl` conforming to the unified schema.
7. **Comprehensive quality reports**: Cleaning, duplicate, conflict, and schema validation reports.
""")

code('''
import sys, json, time
from pathlib import Path
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))

from src.common import *
from src.cleaning.text import clean_text, split_quoted, learn_boilerplate, strip_web_boilerplate
from src.normalization.metadata import (
    normalize_date, normalize_academic_year, normalize_placement_year,
    normalize_department, normalize_company_name
)
from src.normalization.canonical import (
    canonicalize_placement_offer, canonicalize_lmpp_company,
    canonicalize_pdf_page, canonicalize_email, canonicalize_email_attachment,
    validate_canonical_record
)
from src.cleaning.deduplication import DuplicateDetector
from src.cleaning.conflicts import ConflictDetector

S, SRC = settings(), sources()
EXT = ROOT / S["paths"]["extracted"]
CLEANED = ROOT / S["paths"]["cleaned"]; CLEANED.mkdir(parents=True, exist_ok=True)
CANON = ROOT / S["paths"]["canonical"]; CANON.mkdir(parents=True, exist_ok=True)
REPORTS = ROOT / S["paths"]["reports"]; REPORTS.mkdir(parents=True, exist_ok=True)

print("Project root:", ROOT)
''')

md("## 1. Load Extracted Records from Notebook 01")
code('''
# Load all datasets
placement_offers = list(read_jsonl(EXT / "placement_offers.jsonl")) if (EXT / "placement_offers.jsonl").exists() else []
lmpp_companies = list(read_jsonl(EXT / "lmpp_companies.jsonl")) if (EXT / "lmpp_companies.jsonl").exists() else []
pdf_pages = list(read_jsonl(EXT / "pdf_pages.jsonl")) if (EXT / "pdf_pages.jsonl").exists() else []
pdf_docs = {d["sha256"]: d for d in read_jsonl(EXT / "pdf_documents.jsonl")} if (EXT / "pdf_documents.jsonl").exists() else {}
emails = list(read_jsonl(EXT / "emails.jsonl")) if (EXT / "emails.jsonl").exists() else []
email_atts = list(read_jsonl(EXT / "email_attachments.jsonl")) if (EXT / "email_attachments.jsonl").exists() else []
web_pages = list(read_jsonl(EXT / "web_pages.jsonl")) if (EXT / "web_pages.jsonl").exists() else []

print(f"Extracted records loaded:")
print(f"  - Placement offers:    {len(placement_offers):>5}")
print(f"  - LMPP company docs:   {len(lmpp_companies):>5}")
print(f"  - PDF pages:           {len(pdf_pages):>5} (from {len(pdf_docs)} docs)")
print(f"  - Email messages:      {len(emails):>5}")
print(f"  - Email attachments:   {len(email_atts):>5}")
print(f"  - Web pages (manual):  {len(web_pages):>5}")
''')

md("## 2. Clean, Normalize, and Construct Canonical Documents")
code('''
canonical_docs = []
cleaning_stats = {
    "total_input_records": 0,
    "total_canonical_docs": 0,
    "sources": {},
    "unicode_normalizations": 0,
    "whitespace_cleanings": 0,
    "quoted_sections_split": 0
}

# 2.1 Placement Offers (preserve all individually)
c_pl = SRC["rvce_placements_2027"]
for off in placement_offers:
    doc = canonicalize_placement_offer(off, c_pl)
    canonical_docs.append(doc)
cleaning_stats["sources"]["placement_offers"] = len(placement_offers)

# 2.2 LMPP Company Records
c_lm = SRC["lmpp"]
for comp in lmpp_companies:
    doc = canonicalize_lmpp_company(comp, c_lm)
    canonical_docs.append(doc)
cleaning_stats["sources"]["lmpp_companies"] = len(lmpp_companies)

# 2.3 PDF Pages (preserve page references & content)
c_pdf = SRC["pdfs"]
for page in pdf_pages:
    doc_rec = pdf_docs.get(page["doc_sha256"], {})
    doc = canonicalize_pdf_page(page, doc_rec, c_pdf)
    canonical_docs.append(doc)
cleaning_stats["sources"]["pdf_pages"] = len(pdf_pages)

# 2.4 Emails & Attachments (preserve threads, attachments & quotes)
c_em = SRC["email"]
email_by_id = {e["record_id"]: e for e in emails}
for em in emails:
    doc = canonicalize_email(em, c_em)
    canonical_docs.append(doc)
    if doc["metadata"].get("quoted_lines_detected"):
        cleaning_stats["quoted_sections_split"] += 1
cleaning_stats["sources"]["emails"] = len(emails)

for att in email_atts:
    parent_email = email_by_id.get(att["email_record_id"])
    doc = canonicalize_email_attachment(att, parent_email, c_em)
    canonical_docs.append(doc)
cleaning_stats["sources"]["email_attachments"] = len(email_atts)

# 2.5 Web pages (if any)
c_web = SRC["rvce_website"]
for wp in web_pages:
    content_cl = clean_text(wp.get("text", ""))
    doc = {
        "document_id": f"doc_{wp['record_id']}",
        "source_id": c_web["source_id"],
        "source_type": "website",
        "source_name": c_web["source_name"],
        "source_url": wp.get("url"),
        "source_authority": "official",
        "title": wp.get("title") or "RVCE Official Web Page",
        "content": content_cl,
        "created_at": normalize_date(wp.get("extracted_at")),
        "updated_at": normalize_date(wp.get("extracted_at")),
        "academic_year": None,
        "placement_year": None,
        "department": None,
        "category": "institutional",
        "subcategory": "web_page",
        "parent_document_id": None,
        "related_document_ids": [],
        "email_thread_id": None,
        "attachment_ids": [],
        "page_number": None,
        "extraction_method": wp.get("acquisition", "crawler"),
        "metadata": {"headings": wp.get("headings", []), "raw_sha256": wp.get("raw_sha256")},
        "content_hash": sha256_text(content_cl)
    }
    canonical_docs.append(doc)
cleaning_stats["sources"]["web_pages"] = len(web_pages)

cleaning_stats["total_input_records"] = sum(cleaning_stats["sources"].values())
cleaning_stats["total_canonical_docs"] = len(canonical_docs)

print(f"Total canonical documents produced: {len(canonical_docs)}")
assert len(canonical_docs) == cleaning_stats["total_input_records"], "Mismatch between input records and canonical documents!"
''')

md("## 3. Duplicate Detection without Destructive Deletion")
code('''
dup_detector = DuplicateDetector(near_dup_threshold=0.88)

for doc in canonical_docs:
    dup_detector.register_document(
        doc_id=doc["document_id"],
        content=doc["content"],
        source_type=doc["source_type"],
        metadata={"title": doc["title"], "category": doc["category"]}
    )

exact_duplicates = dup_detector.detect_exact_duplicates()
near_duplicates = dup_detector.detect_near_duplicates()

print(f"Exact duplicate groups found: {len(exact_duplicates)}")
total_extra_exact = sum(g['count'] - 1 for g in exact_duplicates)
print(f"Total redundant instances in exact groups: {total_extra_exact}")
print(f"Near-duplicate pairs found (similarity >= 0.88): {len(near_duplicates)}")

# Tag duplicate metadata into canonical docs without deleting any record
exact_map = {}
for g in exact_duplicates:
    # First doc is primary, rest are marked as duplicates with pointer to primary
    primary = g["doc_ids"][0]
    for d in g["doc_ids"][1:]:
        exact_map[d] = primary

for doc in canonical_docs:
    d_id = doc["document_id"]
    doc["metadata"]["is_exact_duplicate"] = d_id in exact_map
    doc["metadata"]["exact_duplicate_of"] = exact_map.get(d_id)

dup_report = {
    "generated_at": utc_now(),
    "total_documents_analyzed": len(canonical_docs),
    "exact_duplicate_groups": len(exact_duplicates),
    "exact_duplicate_instances": total_extra_exact,
    "near_duplicate_pairs": len(near_duplicates),
    "exact_duplicates_sample": exact_duplicates[:25],
    "near_duplicates_sample": near_duplicates[:25],
    "policy": "No duplicate record is deleted. Redundant instances are flagged in metadata with pointer to primary."
}
write_json(REPORTS / "duplicate_report.json", dup_report)
''')

md("## 4. Conflict Detection Across Sources")
code('''
conflict_detector = ConflictDetector()

# Register entities for cross-source conflict detection
for off in placement_offers:
    f = off["fields"]
    conflict_detector.register_placement_offer(
        doc_id=f"doc_offer_{f['id']}",
        company_name=f.get("company", ""),
        branch=f.get("branch", ""),
        ctc_lpa=f.get("ctc_lpa"),
        offer_type=f.get("offer_type"),
        batch=f.get("batch")
    )

for comp in lmpp_companies:
    raw = comp["raw"]
    cid = comp["company_id"]
    conflict_detector.register_lmpp_company(
        doc_id=f"doc_lmpp_{cid}",
        company_name=raw.get("name", ""),
        min_cgpa=raw.get("minCgpa"),
        ctc_rupees=raw.get("totalCtcRupees"),
        roles=raw.get("roles", []),
        visit_year=raw.get("placementVisitYear")
    )

for page in pdf_pages:
    conflict_detector.register_pdf_circular(
        doc_id=f"doc_pdf_{page['record_id']}",
        title=page["file_name"],
        content=page["text"],
        academic_year=normalize_academic_year(page["file_name"])
    )

conflicts = conflict_detector.detect_conflicts()
print(f"Conflicts / Discrepancies detected across sources: {len(conflicts)}")
for c in conflicts[:10]:
    print(f"  - [{c['conflict_type']}] {c['entity']}: {c['description']}")

conflict_report = {
    "generated_at": utc_now(),
    "conflicts_count": len(conflicts),
    "conflicts": conflicts,
    "policy": "All conflicting source records are retained with original source authority and timestamps."
}
write_json(REPORTS / "conflict_report.json", conflict_report)
''')

md("## 5. Schema Validation & Canonical Knowledge Base Storage")
code('''
schema_errors = []
for doc in canonical_docs:
    valid, errs = validate_canonical_record(doc)
    if not valid:
        schema_errors.append({"document_id": doc.get("document_id"), "errors": errs})

print(f"Schema validation errors: {len(schema_errors)}")
assert len(schema_errors) == 0, f"Schema validation failed on {len(schema_errors)} records!"

# Write out canonical knowledge base
canon_path = CANON / "campus_knowledge.jsonl"
n_written = write_jsonl(canon_path, canonical_docs)
print(f"Successfully wrote {n_written} canonical documents to {canon_path.relative_to(ROOT)}")

schema_report = {
    "generated_at": utc_now(),
    "total_records_validated": len(canonical_docs),
    "valid_records": len(canonical_docs) - len(schema_errors),
    "failed_records": len(schema_errors),
    "errors": schema_errors
}
write_json(REPORTS / "schema_validation_report.json", schema_report)
''')

md("## 6. Record Statistics & Cleaning Quality Reports")
code('''
from collections import Counter

type_counts = Counter(d["source_type"] for d in canonical_docs)
auth_counts = Counter(d["source_authority"] for d in canonical_docs)
cat_counts = Counter(d["category"] for d in canonical_docs)

stats = {
    "generated_at": utc_now(),
    "total_canonical_documents": len(canonical_docs),
    "source_type_breakdown": dict(type_counts),
    "source_authority_breakdown": dict(auth_counts),
    "category_breakdown": dict(cat_counts),
    "content_length_stats": {
        "min": min(len(d["content"]) for d in canonical_docs),
        "max": max(len(d["content"]) for d in canonical_docs),
        "avg": round(sum(len(d["content"]) for d in canonical_docs) / len(canonical_docs), 1)
    }
}
write_json(REPORTS / "record_statistics.json", stats)

# Write Cleaning Report
cleaning_report = {
    "generated_at": utc_now(),
    "cleaning_stats": cleaning_stats,
    "exact_duplicates": total_extra_exact,
    "near_duplicate_pairs": len(near_duplicates),
    "conflicts_flagged": len(conflicts),
    "schema_validation_status": "PASS" if not schema_errors else "FAIL"
}
write_json(REPORTS / "cleaning_report.json", cleaning_report)

print("Record Statistics Summary:")
print(json.dumps(stats, indent=2))
''')

nb["cells"] = C
nb.metadata["kernelspec"] = {"name": "campus-rag", "display_name": "campus-rag", "language": "python"}
out = Path(__file__).resolve().parents[1] / "notebooks" / "02_data_cleaning_and_normalization.ipynb"
nbf.write(nb, out)
print("wrote", out)
