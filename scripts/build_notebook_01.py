"""Builds notebooks/01_data_ingestion.ipynb (cells live here so the notebook is reproducible from source)."""
import nbformat as nbf
from pathlib import Path

nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip("\n")))

md("""# Notebook 01 — Data Ingestion
Raw, **non-destructively** extracted records from the five source categories. No cleaning happens here (Notebook 02).
Every limitation (blocked, login-gated, pending) is recorded in the manifests and the ingestion report; nothing is fabricated.""")

code('''
import sys, json, time
from pathlib import Path
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))
from src.common import *
from src.ingestion import web_crawler, lmpp, placements, report as rep_mod
from src.pdf.extract import process_pdf
from src.email import mbox_parser

S, SRC = settings(), sources()
EXT = ROOT / S["paths"]["extracted"]; EXT.mkdir(parents=True, exist_ok=True)
(EXT / "manifests").mkdir(exist_ok=True)
RAW_WEB = ROOT / S["paths"]["raw_web"]
parts = {}   # per-source summaries -> ingestion report
print("project root:", ROOT)
''')

md("## 0. Inspect actual inputs")
code('''
pdf_dir = ROOT / SRC["pdfs"]["dir"]
pdfs = sorted(pdf_dir.glob("*.pdf"))
print(f"PDFs in {pdf_dir.relative_to(ROOT)}: {len(pdfs)} (config expects {SRC['pdfs']['expected_count']})")
for p in pdfs: print(f"  {p.stat().st_size:>10,}  {p.name}")

ecfg = SRC["email"]
cands = list((ROOT / ecfg["dir"]).glob(ecfg["glob"]))
location = "data/raw/email"
if not cands:
    for fb in ecfg["fallback_paths"]:
        cands += list((ROOT / fb).glob(ecfg["glob"]))
    location = "project root fallback (read in place, never moved/modified)"
print(f"\\nMBOX candidates: {[str(c.relative_to(ROOT)) for c in cands]}  [{location}]")
for c in cands: print(f"  {c.stat().st_size:,} bytes")
''')

md("## 1. Source registry")
code('''
registry = []
for k, v in SRC.items():
    registry.append({"key": k, **{kk: vv for kk, vv in v.items() if kk in ("source_id","source_type","source_name","source_authority","base_url","dir")}, "registered_at": utc_now()})
write_json(EXT / "source_registry.json", registry)
pd_registry = [(r["source_id"], r["source_type"], r["source_authority"]) for r in registry]
for r in pd_registry: print(r)
''')

md("""## 2. Source 1 — RVCE official website
`robots.txt` is checked first. If the site refuses the request (HTTP 401/403) the crawl is **not** performed and no evasion is attempted;
the limitation is recorded. Pages saved manually from a browser into `data/raw/web/rvce_manual/` are ingested instead/in addition.""")
code('''
c1 = SRC["rvce_website"]
web = web_crawler.crawl(c1, S["http"], RAW_WEB / "rvce")
WP = EXT / "web_pages.jsonl"
have = {r["raw_sha256"] for r in read_jsonl(WP)} if WP.exists() else set()   # incremental: never duplicate existing records
fresh = [p for p in web["pages"] if p["raw_sha256"] not in have]
if fresh:
    with open(WP, "a", encoding="utf-8", newline="\\n") as f:
        for p in fresh: f.write(json.dumps(p, ensure_ascii=False, default=str) + "\\n")
WP.touch(exist_ok=True)
manual = web_crawler.ingest_manual_incremental(c1, WP)   # idempotent; appends only new/changed browser-saved pages
pages = list(read_jsonl(WP))
print("robots:", {k: v for k, v in web["robots"].items() if k != "text"})
print("limitations:", web["limitations"])
print("crawled new:", len(fresh), "| manual new:", len(manual["new"]), "| manual skipped (already ingested):", len(manual["skipped_already_ingested"]), "| failed:", len(web["failed"] + manual["failed"]))
status = "EXTRACTED" if pages else ("BLOCKED" if web["limitations"] else "EMPTY")
parts["website"] = {"status": status, "pages_discovered": len(web["discovered"]), "pages_extracted": len(pages),
    "documents_linked": len(web["documents_linked"]), "manual_pages_new": len(manual["new"]), "failed": web["failed"] + manual["failed"], "warnings": web["warnings"],
    "limitations": web["limitations"] + ([] if pages else [{"type": "no_website_content", "detail": "No RVCE website content was obtainable. Supply browser-saved pages in " + c1["manual_html_dir"] + " or re-run when access is permitted."}])}
write_json(EXT / "manifests" / "rvce_website_manifest.json", {k: v for k, v in web.items() if k != "pages"} | {"manual": manual, "page_ids": [p["record_id"] for p in pages]})
''')

md("""## 3. Source 2 — Last Minute Placement Prep (third-party)
Client-rendered SPA; the data lives in a same-origin JSON API. Only endpoints that answer anonymously are read; login-gated ones are probed once and recorded.""")
code('''
c2 = SRC["lmpp"]
lm = lmpp.run(c2, S["http"], RAW_WEB / "lmpp")
n = write_jsonl(EXT / "lmpp_companies.jsonl", lm["company_records"])
print("endpoints:"); [print("  ", e["endpoint"], e.get("status"), e.get("bytes", "")) for e in lm["endpoints"]]
print("company records:", n, "| names endpoint:", lm["names_count"])
print("limitations:"); [print("  ", l) for l in lm["limitations"]]
parts["lmpp"] = {"status": "EXTRACTED" if n else "EMPTY", "pages_discovered": len(lm["endpoints"]), "records_extracted": n,
    "failed": lm["failed"], "warnings": lm["warnings"], "limitations": lm["limitations"]}
write_json(EXT / "manifests" / "lmpp_manifest.json", {k: v for k, v in lm.items() if k != "company_records"} | {"record_ids": [r["record_id"] for r in lm["company_records"]]})
''')

md("""## 4. Source 3 — RVCE Placements 2027 offers
The `/offers` page is an SPA shell. Inspecting its JS shows it reads a public Supabase REST table with its own embedded publishable key.
We read exactly that anonymous source, one record per row, exactly as served.""")
code('''
c3 = SRC["rvce_placements_2027"]
pl = placements.run(c3, S["http"], RAW_WEB / "placements2027")
n = write_jsonl(EXT / "placement_offers.jsonl", pl["offers"])
print("site_state:", pl.get("site_state"))
print("offers fetched:", n, "| source-reported total:", pl.get("source_reported_total"), "| pages:", pl.get("pages_fetched"))
print("limitations:", pl["limitations"], "| warnings:", pl["warnings"], "| failed:", pl["failed"])
if pl["offers"]: print("sample:", json.dumps(pl["offers"][0]["fields"], ensure_ascii=False))
parts["placements"] = {"status": "EXTRACTED" if n else "EMPTY", "pages_discovered": len(pl["site_pages"]), "records_extracted": n,
    "source_reported_total": pl.get("source_reported_total") or 0, "failed": pl["failed"], "warnings": pl["warnings"], "limitations": pl["limitations"]}
write_json(EXT / "manifests" / "placements_manifest.json", {k: v for k, v in pl.items() if k != "offers"} | {"record_ids": [r["record_id"] for r in pl["offers"]]})
''')

md("""## 5. Source 4 — PDFs
Native text (PyMuPDF + pdfplumber cross-check), tables (two engines), local OCR (RapidOCR/ONNX, CPU) for image-only pages. Every page gets a status; none is silently skipped.""")
code('''
c4, pcfg = SRC["pdfs"], S["pdf"]
doc_recs, page_recs = [], []
if not pdfs:
    parts["pdfs"] = {"status": "PENDING", "documents_extracted": 0, "pages_processed": 0, "failed": [], "warnings": [], "limitations": [{"type": "pending", "detail": "No PDFs found in " + c4["dir"]}]}
    print("PDFs PENDING")
else:
    for p in pdfs:
        t0 = time.time()
        d, pg = process_pdf(p, pcfg, c4["source_id"])
        doc_recs.append(d); page_recs += pg
        print(f"{d['status']:8} pages={d.get('page_count')} ocr_pages={d.get('ocr_pages')} {d.get('page_status_counts')} {time.time()-t0:5.1f}s  {p.name}")
    write_jsonl(EXT / "pdf_pages.jsonl", page_recs)
    write_jsonl(EXT / "pdf_documents.jsonl", doc_recs)
    failed = [{"file": r["file_name"], "page": r["page_number"], "status": r["status"], "errors": r["errors"], "warnings": r["warnings"]} for r in page_recs if r["status"] in ("FAILED", "EMPTY", "LOW_QUALITY")]
    write_json(EXT / "pdf_failure_report.json", failed)
    parts["pdfs"] = {"status": "EXTRACTED" if doc_recs else "EMPTY", "documents_extracted": sum(d["status"] != "FAILED" for d in doc_recs),
        "pages_processed": len(page_recs), "ocr_pages": sum(r["ocr_attempted"] for r in page_recs), "pages_needing_review": len(failed),
        "failed": [f for f in failed if f["status"] == "FAILED"], "warnings": [{"warning": f"{f['file']} p{f['page']}: {f['status']} {f['warnings']}"} for f in failed if f["status"] != "FAILED"], "limitations": []}
    write_json(EXT / "manifests" / "pdf_manifest.json", {"documents": doc_recs, "page_ids": [r["record_id"] for r in page_recs]})
print(parts["pdfs"]["status"], {k: v for k, v in parts["pdfs"].items() if isinstance(v, int)})
''')

md("""## 6. Source 5 — Gmail Takeout MBOX (local only)
Streamed, read-only. Integrity (size, mtime, SHA-256) is recorded before and after parsing to prove the original is untouched. No network calls are made in this cell.""")
code('''
att_root = ROOT / S["email"]["attachments_dir"]
emails, atts = [], []
if not cands:
    parts["email"] = {"status": "PENDING", "records_extracted": 0, "attachments_extracted": 0, "failed": [], "warnings": [], "limitations": [{"type": "pending", "detail": "No .mbox in " + ecfg["dir"]}]}
    print("MBOX PENDING")
else:
    mbox = cands[0]
    st0 = mbox.stat(); h0 = sha256_file(mbox)
    t0 = time.time(); fails = []
    for idx, off, raw in mbox_parser.iter_raw_messages(mbox):
        try:
            e, a = mbox_parser.parse_message(idx, off, raw, S["email"], att_root)
        except Exception as ex:
            fails.append({"mbox_index": idx, "offset": off, "error": repr(ex)}); continue
        emails.append(e); atts += a
        if (idx + 1) % 500 == 0: print(f"  {idx+1} messages, {len(atts)} attachments, {time.time()-t0:.0f}s")
    threads = mbox_parser.reconstruct_threads(emails)
    st1 = mbox.stat(); h1 = sha256_file(mbox)
    integrity = {"path": str(mbox.relative_to(ROOT)), "size_before": st0.st_size, "size_after": st1.st_size, "mtime_before": st0.st_mtime, "mtime_after": st1.st_mtime,
                 "sha256_before": h0, "sha256_after": h1, "unchanged": (h0 == h1 and st0.st_size == st1.st_size and st0.st_mtime == st1.st_mtime)}
    print("integrity:", integrity)
    assert integrity["unchanged"], "MBOX changed during ingestion!"
    write_jsonl(EXT / "emails.jsonl", emails)
    write_jsonl(EXT / "email_attachments.jsonl", atts)
    write_json(EXT / "email_threads.json", threads)
    exp = ecfg["expected_messages"]
    warns = []
    if len(emails) != exp: warns.append({"warning": f"parsed {len(emails)} messages; user-stated expectation was ~{exp}"})
    warns += [{"warning": f"{e['record_id']}: {w}"} for e in emails for w in e["warnings"]]
    ef = fails + [{"record_id": e["record_id"], "errors": e["errors"]} for e in emails if e["errors"]]
    parts["email"] = {"status": "EXTRACTED", "records_extracted": len(emails), "attachments_extracted": len(atts), "threads": len(threads),
        "failed": ef, "warnings": warns, "limitations": []}
    write_json(EXT / "manifests" / "email_manifest.json", {"mbox": integrity, "message_count": len(emails), "attachment_count": len(atts), "thread_count": len(threads), "parse_failures": fails,
        "attachment_text_methods": {m: sum(1 for a in atts if a["text_method"] == m) for m in {a["text_method"] for a in atts}}})
    print(f"emails={len(emails)} attachments={len(atts)} threads={len(threads)} failures={len(ef)} in {time.time()-t0:.0f}s")
''')

md("## 7. Ingestion report")
code('''
report = rep_mod.build_report(parts)
rd = ROOT / S["paths"]["reports"]; rd.mkdir(parents=True, exist_ok=True)
write_json(rd / "ingestion_report.json", report)
(rd / "ingestion_report.md").write_text(rep_mod.to_markdown(report), encoding="utf-8")
print(json.dumps(report["totals"], indent=2))
print("pending:", report["pending"])
for l in report["limitations"]: print("LIMITATION:", l["source"], "-", l.get("detail"))
''')

nb["cells"] = C
nb.metadata["kernelspec"] = {"name": "campus-rag", "display_name": "campus-rag", "language": "python"}
out = Path(__file__).resolve().parents[1] / "notebooks" / "01_data_ingestion.ipynb"
nbf.write(nb, out)
print("wrote", out)
