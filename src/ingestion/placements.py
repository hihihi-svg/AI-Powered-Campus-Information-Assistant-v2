"""RVCE Placements 2027: discover the public data source the SPA itself uses (Supabase REST) and fetch every offer row."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin

from src.common import ROOT, Http, get_logger, sha256_bytes, sha256_text, utc_now

log = get_logger("placements")


def discover_backend(base_url: str, http: Http, raw_dir: Path) -> dict:
    """Find Supabase URL + publishable key in the site's public JS assets (same as the browser does)."""
    d = {"pages": [], "assets": [], "supabase_url": None, "publishable_key": None, "errors": []}
    r, err = http.get(urljoin(base_url, "/offers"))
    if r is None:
        d["errors"].append(err); return d
    (raw_dir / "offers.html").write_bytes(r.content)
    html = r.text
    assets = set(re.findall(r'(?:src|href)="(/assets/[^"]+\.js)"', html))
    for a in sorted(assets):
        ar, e = http.get(urljoin(base_url, a))
        if ar is None or ar.status_code != 200:
            d["errors"].append(f"{a}: {e or ar.status_code}"); continue
        (raw_dir / a.strip("/").replace("/", "_")).write_bytes(ar.content)
        d["assets"].append({"path": a, "bytes": len(ar.content), "sha256": sha256_bytes(ar.content)})
        t = ar.text
        m = re.search(r'https://[a-z0-9]+\.supabase\.co', t)
        k = re.search(r'sb_publishable_[A-Za-z0-9_\-]+', t)
        if m and k:
            d["supabase_url"], d["publishable_key"] = m.group(0), k.group(0)
    return d


def run(cfg: dict, settings_http: dict, raw_dir: Path) -> dict:
    http = Http(settings_http, delay=0.5)
    raw_dir.mkdir(parents=True, exist_ok=True)
    out = {"source_id": cfg["source_id"], "offers": [], "failed": [], "limitations": [], "warnings": [],
           "started_at": utc_now(), "site_pages": []}
    for u in cfg["page_urls"]:
        r, err = http.get(u)
        out["site_pages"].append({"url": u, "status": getattr(r, "status_code", None), "error": err,
                                  "note": "Client-rendered SPA shell; offer data comes from the backend API below."})
    d = discover_backend(cfg["base_url"], http, raw_dir)
    out["discovery"] = {k: (v if k != "publishable_key" else "<redacted-in-report>") for k, v in d.items()}
    if not (d["supabase_url"] and d["publishable_key"]):
        out["limitations"].append({"type": "backend_not_discovered", "detail": "; ".join(map(str, d["errors"])) or "no endpoint found"})
        out["finished_at"] = utc_now(); return out

    rest = d["supabase_url"] + "/rest/v1/"
    hdr = {"apikey": d["publishable_key"], "Accept": "application/json"}
    r, err = http.get(rest + f"{cfg['supabase_state_table']}?select=id,active_version,last_synced_at,final_count,non_final_count&id=eq.1", headers=hdr)
    if r is None or r.status_code != 200:
        out["limitations"].append({"type": "state_unreadable", "detail": err or f"HTTP {r.status_code}"})
        out["finished_at"] = utc_now(); return out
    state = r.json()[0] if r.json() else None
    out["site_state"] = state
    if not state or not state.get("active_version"):
        out["limitations"].append({"type": "no_active_version", "detail": str(state)})
        out["finished_at"] = utc_now(); return out

    cols = "id,branch,batch,status,company,gender,ctc_lpa,base_lpa,stipend_kpm,offer_type,dream_category,location"
    ver = state["active_version"]
    n, ps, pages = 0, cfg["page_size"], 0
    t = utc_now()
    while True:
        url = (rest + f"{cfg['supabase_table']}?select={cols}&version=eq.{ver}"
               f"&order=branch.asc,company.asc,id.asc&limit={ps}&offset={n}")
        r, err = http.get(url, headers=hdr)
        if r is None or r.status_code != 200:
            out["failed"].append({"offset": n, "error": err or f"HTTP {r.status_code}: {r.text[:200]}"}); break
        rows = r.json(); pages += 1
        (raw_dir / f"placement_offers_v{ver}_{n}.json").write_bytes(r.content)
        for row in rows:
            out["offers"].append({
                "record_id": f"offer_{row['id']}", "source_id": cfg["source_id"], "source_authority": cfg["source_authority"],
                "source_url": cfg["base_url"] + "offers", "offer_id": row["id"], "data_version": ver,
                "fields": row,  # raw fields exactly as served; nothing invented or merged
                "extracted_at": t,
                "content_sha256": sha256_text(repr(sorted(row.items(), key=lambda kv: kv[0]))),
            })
        n += len(rows)
        if len(rows) < ps:
            break
    out["pages_fetched"] = pages
    expected = None
    if state.get("final_count") is not None and state.get("non_final_count") is not None:
        expected = state["final_count"] + state["non_final_count"]
    out["source_reported_total"] = expected
    if expected is not None and expected != len(out["offers"]):
        out["warnings"].append({"warning": f"fetched {len(out['offers'])} offers but site_state reports {expected}"})
    ids = [o["offer_id"] for o in out["offers"]]
    if len(ids) != len(set(ids)):
        out["warnings"].append({"warning": "duplicate offer ids returned by API (kept as served)"})
    out["finished_at"] = utc_now()
    return out
