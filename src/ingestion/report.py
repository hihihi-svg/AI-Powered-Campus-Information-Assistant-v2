"""Ingestion report aggregation (JSON + Markdown)."""
from __future__ import annotations

from src.common import utc_now


def build_report(parts: dict) -> dict:
    """parts: dict with keys website, lmpp, placements, pdfs, email -> summary dicts (each has status/counts/warnings/failed/limitations)."""
    rep = {"generated_at": utc_now(), "sources": parts, "totals": {}, "failed_records": [], "warnings": [], "limitations": [], "pending": []}
    for name, p in parts.items():
        rep["failed_records"] += [{"source": name, **f} for f in p.get("failed", [])]
        rep["warnings"] += [{"source": name, **w} for w in p.get("warnings", [])]
        rep["limitations"] += [{"source": name, **l} for l in p.get("limitations", [])]
        if p.get("status") == "PENDING":
            rep["pending"].append(name)
    g = lambda s, k: (parts.get(s) or {}).get(k, 0) or 0
    rep["totals"] = {
        "pages_discovered": g("website", "pages_discovered") + g("lmpp", "pages_discovered") + g("placements", "pages_discovered"),
        "pages_extracted": g("website", "pages_extracted"),
        "documents_extracted": g("website", "pages_extracted") + g("lmpp", "records_extracted") + g("placements", "records_extracted")
        + g("pdfs", "documents_extracted") + g("email", "records_extracted"),
        "pdf_pages_processed": g("pdfs", "pages_processed"),
        "emails_processed": g("email", "records_extracted"),
        "attachments_extracted": g("email", "attachments_extracted"),
        "placement_offers": g("placements", "records_extracted"),
        "lmpp_company_records": g("lmpp", "records_extracted"),
        "failed_records": len(rep["failed_records"]),
        "warnings": len(rep["warnings"]),
        "limitations": len(rep["limitations"]),
    }
    return rep


def to_markdown(rep: dict) -> str:
    L = ["# Ingestion Report", "", f"Generated: {rep['generated_at']}", "", "## Totals", "", "| Metric | Value |", "|---|---|"]
    for k, v in rep["totals"].items():
        L.append(f"| {k} | {v} |")
    L += ["", "## Per-source status", "", "| Source | Status | Key counts |", "|---|---|---|"]
    for n, p in rep["sources"].items():
        c = {k: v for k, v in p.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
        L.append(f"| {n} | {p.get('status')} | {', '.join(f'{k}={v}' for k, v in c.items())} |")
    if rep["pending"]:
        L += ["", "## Pending sources", ""] + [f"- {x}" for x in rep["pending"]]
    L += ["", "## Limitations (recorded, not bypassed)", ""]
    L += [f"- **{l['source']}** — {l.get('type')}: {l.get('detail')} {l.get('endpoint', '')}" for l in rep["limitations"]] or ["- none"]
    L += ["", "## Failed records", ""]
    L += [f"- **{f['source']}**: {f}" for f in rep["failed_records"][:100]] or ["- none"]
    L += ["", "## Warnings", ""]
    L += [f"- **{w['source']}**: {w.get('warning') or w}" for w in rep["warnings"][:200]] or ["- none"]
    return "\n".join(L) + "\n"
