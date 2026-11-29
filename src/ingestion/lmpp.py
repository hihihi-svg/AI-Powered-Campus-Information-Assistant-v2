"""Last Minute Placement Prep (third-party). Public JSON API only; login-gated endpoints are probed and recorded, never bypassed."""
from __future__ import annotations

import json
import re
from pathlib import Path

from src.common import ROOT, Http, get_logger, sha256_bytes, sha256_text, utc_now

log = get_logger("lmpp")


def _fmt_company(c: dict) -> str:
    """Faithful text rendering of a company record (only fields that are present)."""
    L = [f"Company: {c.get('name')}"]
    def add(label, key):
        v = c.get(key)
        if v not in (None, "", [], {}):
            L.append(f"{label}: {v}")
    add("Visit type", "type"); add("Business model", "business_model"); add("Category", "category")
    add("Cluster", "cluster"); add("Date of visit", "date_of_visit"); add("Eligibility", "eligibility")
    add("Minimum CGPA", "minCgpa"); add("Focus tags", "focusTags")
    if c.get("focusTags"):
        L[-1] = "Focus tags: " + ", ".join(c["focusTags"])
    add("Total students placed (as listed)", "totalGotIn"); add("Placed by year", "totalGotInByYear")
    add("Placement visit year", "placementVisitYear"); add("Total CTC (rupees)", "totalCtcRupees")
    for i, r in enumerate(c.get("roles") or [], 1):
        L.append(f"Role {i}: " + json.dumps(r, ensure_ascii=False))
    return "\n".join(L)


def run(cfg: dict, settings_http: dict, raw_dir: Path) -> dict:
    http = Http(settings_http, delay=cfg["delay_seconds"])
    base = cfg["base_url"].rstrip("/")
    raw_dir.mkdir(parents=True, exist_ok=True)
    out = {"source_id": cfg["source_id"], "robots": None, "endpoints": [], "company_records": [],
           "limitations": [], "warnings": [], "failed": [], "started_at": utc_now()}

    r, err = http.get(base + "/robots.txt")
    if r is not None and r.status_code == 200:
        sig = re.findall(r"Content-Signal:\s*(.+)", r.text)
        out["robots"] = {"status": 200, "content_signal": sig, "text_sha256": sha256_text(r.text)}
        (raw_dir / "robots.txt").write_text(r.text, encoding="utf-8")
        out["warnings"].append({"warning": "robots.txt Content-Signal: " + "; ".join(sig) +
                                " -> ai-train=no respected (no training); content used for retrieval reference only."})
    else:
        out["robots"] = {"status": getattr(r, "status_code", None), "error": err}

    # SPA shell evidence (the page itself carries no content)
    r, err = http.get(base + "/")
    if r is not None:
        (raw_dir / "index.html").write_bytes(r.content)
        out["spa_shell"] = {"status": r.status_code, "bytes": len(r.content),
                            "note": "Client-rendered React SPA; content is loaded from same-origin JSON API."}

    payloads = {}
    for ep in cfg["public_api_endpoints"]:
        r, err = http.get(base + ep, headers={"Accept": "application/json"})
        rec = {"endpoint": ep, "url": base + ep, "fetched_at": utc_now(), "status": getattr(r, "status_code", None), "error": err}
        if r is not None and r.status_code == 200:
            rec["bytes"] = len(r.content); rec["sha256"] = sha256_bytes(r.content)
            fn = ep.strip("/").replace("/", "_") + ".json"
            (raw_dir / fn).write_bytes(r.content)
            rec["raw_path"] = str((raw_dir / fn).relative_to(ROOT))
            try:
                payloads[ep] = r.json()
            except ValueError as e:
                out["failed"].append({"endpoint": ep, "error": repr(e)})
        else:
            out["failed"].append({"endpoint": ep, "error": err or f"HTTP {getattr(r, 'status_code', None)}"})
        out["endpoints"].append(rec)

    # Probe documented auth-gated endpoints once to record the limitation honestly
    for ep in ["/api/experiences", "/api/leaderboard"]:
        r, err = http.get(base + ep, headers={"Accept": "application/json"})
        st = getattr(r, "status_code", None)
        out["endpoints"].append({"endpoint": ep, "status": st, "probed_at": utc_now(), "gated": st in (401, 403)})
        if st in (401, 403):
            out["limitations"].append({"type": "login_required", "endpoint": ep, "http_status": st,
                "detail": "Interview experiences / per-company detail require a signed-in account; not accessed."})
    out["limitations"].append({"type": "login_required", "endpoint": "/api/companies/{id}", "http_status": 401,
        "detail": "Per-company detail (interview rounds, questions) requires sign-in; only the public company listing was extracted."})

    comps = payloads.get("/api/companies") or []
    names = {n["_id"]: n["name"] for n in payloads.get("/api/companies/names", []) if isinstance(n, dict)}
    t = utc_now()
    for c in comps:
        text = _fmt_company(c)
        out["company_records"].append({
            "record_id": f"lmpp_company_{c['_id']}", "source_id": cfg["source_id"], "source_authority": cfg["source_authority"],
            "source_url": base + "/api/companies", "company_id": c["_id"], "company_name": c.get("name"),
            "name_in_names_endpoint": names.get(c["_id"]), "text": text, "raw": c,
            "extracted_at": t, "content_sha256": sha256_text(json.dumps(c, sort_keys=True, ensure_ascii=False)),
        })
    out["settings"] = payloads.get("/api/companies/placement-hub-settings")
    out["names_count"] = len(names)
    out["finished_at"] = utc_now()
    return out
