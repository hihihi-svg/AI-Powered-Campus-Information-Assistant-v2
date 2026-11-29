"""RVCE official website: robots-aware polite crawler + manual-HTML ingestion."""
from __future__ import annotations

import json
import re
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from urllib import robotparser
from urllib.parse import urldefrag, urljoin, urlparse

from bs4 import BeautifulSoup

from src.common import ROOT, Http, get_logger, sha256_bytes, sha256_text, utc_now

log = get_logger("web")
SKIP_EXT = re.compile(r"\.(jpg|jpeg|png|gif|svg|webp|ico|css|js|zip|rar|mp4|mp3|woff2?|ttf)(\?|$)", re.I)
DOC_EXT = re.compile(r"\.(pdf|docx?|xlsx?|pptx?)(\?|$)", re.I)


def check_robots(base_url: str, http: Http) -> dict:
    """Return robots status. allowed=None means 'cannot determine / blocked' -> do not crawl."""
    ru = urljoin(base_url, "/robots.txt")
    r, err = http.get(ru)
    info = {"robots_url": ru, "checked_at": utc_now(), "status": None, "text": None, "parser": None,
            "can_crawl": False, "reason": None}
    if r is None:
        info["reason"] = f"robots.txt unreachable: {err}"
        return info
    info["status"] = r.status_code
    if r.status_code == 200:
        info["text"] = r.text
        rp = robotparser.RobotFileParser()
        rp.parse(r.text.splitlines())
        info["parser"] = rp
        info["can_crawl"] = True
        info["reason"] = "robots.txt parsed"
    elif r.status_code == 404:
        info["can_crawl"] = True
        info["reason"] = "robots.txt not found (404): no restrictions declared"
    else:
        info["reason"] = (f"robots.txt returned HTTP {r.status_code}. Treated as an access restriction; "
                          "crawl not performed and no block-evasion attempted.")
    return info


def _extract(html: str, url: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(strip=True) if soup.title else None
    metas = {}
    for m in soup.find_all("meta"):
        k = m.get("name") or m.get("property")
        if k and m.get("content"):
            metas[k] = m["content"]
    links = []
    for a in soup.find_all("a", href=True):
        h = urldefrag(urljoin(url, a["href"]))[0]
        if h.startswith("http"):
            links.append({"url": h, "text": a.get_text(" ", strip=True)[:200]})
    headings = [{"level": int(h.name[1]), "text": h.get_text(" ", strip=True)} for h in soup.find_all(re.compile("^h[1-6]$"))]
    tables = []
    for t in soup.find_all("table"):
        rows = [[c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])] for tr in t.find_all("tr")]
        tables.append(rows)
    # Non-destructive: keep full visible text (incl. nav/footer); boilerplate removal happens in Notebook 02.
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text("\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return {"title": title, "meta": metas, "headings": headings, "tables": tables, "links": links, "text": text}


def crawl(cfg: dict, settings_http: dict, raw_dir: Path) -> dict:
    out = {"source_id": cfg["source_id"], "robots": None, "discovered": [], "pages": [], "failed": [],
           "documents_linked": [], "limitations": [], "warnings": [], "started_at": utc_now()}
    http = Http(settings_http, delay=cfg["delay_seconds"])
    rob = check_robots(cfg["base_url"], http)
    out["robots"] = {k: v for k, v in rob.items() if k != "parser"}
    if not rob["can_crawl"]:
        out["limitations"].append({"type": "robots_or_access_block", "detail": rob["reason"], "url": rob["robots_url"]})
        out["finished_at"] = utc_now()
        return out
    rp = rob["parser"]
    ua = settings_http["user_agent"]
    allowed = set(cfg["allowed_domains"])
    queue = deque((u, 0) for u in cfg["seed_urls"])
    seen = {urldefrag(u)[0] for u in cfg["seed_urls"]}
    raw_dir.mkdir(parents=True, exist_ok=True)
    while queue and len(out["pages"]) < cfg["max_pages"]:
        url, depth = queue.popleft()
        out["discovered"].append(url)
        if rp and not rp.can_fetch(ua, url):
            out["warnings"].append({"url": url, "warning": "disallowed by robots.txt"})
            continue
        r, err = http.get(url)
        if r is None or r.status_code != 200:
            out["failed"].append({"url": url, "error": err or f"HTTP {r.status_code}"})
            continue
        ctype = r.headers.get("content-type", "")
        if "html" not in ctype:
            if DOC_EXT.search(url):
                out["documents_linked"].append({"url": url, "content_type": ctype})
            continue
        h = sha256_bytes(r.content)
        (raw_dir / f"{h[:16]}.html").write_bytes(r.content)
        d = _extract(r.text, r.url)
        out["pages"].append({
            "record_id": f"web_{h[:16]}", "source_id": cfg["source_id"], "url": url, "final_url": r.url,
            "http_status": r.status_code, "content_type": ctype, "depth": depth, "title": d["title"],
            "meta": d["meta"], "headings": d["headings"], "tables": d["tables"], "text": d["text"],
            "last_modified_header": r.headers.get("last-modified"), "extracted_at": utc_now(),
            "raw_html_path": str((raw_dir / f"{h[:16]}.html").relative_to(ROOT)), "raw_sha256": h,
            "text_sha256": sha256_text(d["text"]), "outlinks": len(d["links"]),
        })
        if depth < cfg["max_depth"]:
            for l in d["links"]:
                lu = l["url"]
                host = urlparse(lu).netloc.lower()
                if host not in allowed:
                    continue
                if DOC_EXT.search(lu):
                    out["documents_linked"].append({"url": lu, "anchor": l["text"], "found_on": url})
                    continue
                if SKIP_EXT.search(lu) or lu in seen:
                    continue
                seen.add(lu)
                queue.append((lu, depth + 1))
    out["finished_at"] = utc_now()
    return out


def _page_url(html: str, meta: dict) -> str | None:
    m = re.search(r"saved from url=\(\d+\)(\S+)", html)
    if m:
        return m.group(1)
    mm = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)', html, re.I)
    return mm.group(1) if mm else meta.get("og:url")


def ingest_manual_incremental(cfg: dict, pages_path: Path) -> dict:
    """Idempotent, incremental ingestion of browser-saved pages.

    - Ledger = existing records in pages_path (keyed by raw_sha256). A file whose bytes were already ingested is skipped
      (even if renamed), so re-running never duplicates records.
    - A NEW file for a URL that already exists with different bytes is ingested as a new version
      (`supersedes_record_id`); the old record is retained untouched.
    - New records are appended; nothing existing is rewritten or removed.
    """
    from src.common import read_jsonl

    d = ROOT / cfg["manual_html_dir"]
    d.mkdir(parents=True, exist_ok=True)
    existing = list(read_jsonl(pages_path)) if pages_path.exists() else []
    seen_hash = {r["raw_sha256"]: r["record_id"] for r in existing if r.get("raw_sha256")}
    by_url = {}
    for r in existing:
        if r.get("url"):
            by_url[r["url"]] = r["record_id"]
    res = {"dir": cfg["manual_html_dir"], "files_seen": 0, "new": [], "skipped_already_ingested": [], "failed": [],
           "new_versions": [], "existing_records_before": len(existing), "checked_at": utc_now()}
    new_recs = []
    for p in sorted(list(d.glob("*.htm")) + list(d.glob("*.html"))):
        res["files_seen"] += 1
        try:
            b = p.read_bytes()
            h = sha256_bytes(b)
            if h in seen_hash:
                res["skipped_already_ingested"].append({"file": p.name, "record_id": seen_hash[h]})
                continue
            html = b.decode("utf-8", errors="replace")
            e = _extract(html, "")
            url = _page_url(html, e["meta"])
            rec = {
                "record_id": f"web_manual_{h[:16]}", "source_id": cfg["source_id"], "url": url, "title": e["title"],
                "meta": e["meta"], "headings": e["headings"], "tables": e["tables"], "text": e["text"],
                "last_modified_header": e["meta"].get("article:modified_time") or e["meta"].get("last-modified"),
                "extracted_at": utc_now(), "manual_file": str(p.relative_to(ROOT)),
                "file_mtime": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
                "raw_sha256": h, "text_sha256": sha256_text(e["text"]), "acquisition": "manual_browser_save",
                "supersedes_record_id": by_url.get(url) if url else None,
            }
            if rec["supersedes_record_id"]:
                res["new_versions"].append({"record_id": rec["record_id"], "supersedes": rec["supersedes_record_id"], "url": url})
            seen_hash[h] = rec["record_id"]
            if url:
                by_url[url] = rec["record_id"]
            new_recs.append(rec)
            res["new"].append(rec["record_id"])
        except Exception as ex:  # noqa: BLE001
            res["failed"].append({"file": p.name, "error": repr(ex)})
    if new_recs:
        pages_path.parent.mkdir(parents=True, exist_ok=True)
        with open(pages_path, "a", encoding="utf-8", newline="\n") as f:
            for r in new_recs:
                f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    res["existing_records_after"] = len(existing) + len(new_recs)
    return res


def ingest_manual_html(cfg: dict) -> dict:
    """Ingest browser-saved HTML pages dropped into manual_html_dir (user-supplied; no network)."""
    d = ROOT / cfg["manual_html_dir"]
    res = {"dir": cfg["manual_html_dir"], "pages": [], "failed": []}
    if not d.exists():
        return res
    for p in sorted(d.glob("*.htm*")):
        try:
            b = p.read_bytes()
            html = b.decode("utf-8", errors="replace")
            m = re.search(r"saved from url=\(\d+\)(\S+)", html)
            url = m.group(1) if m else None
            e = _extract(html, url or "")
            res["pages"].append({
                "record_id": f"web_manual_{sha256_bytes(b)[:16]}", "source_id": cfg["source_id"], "url": url,
                "title": e["title"], "meta": e["meta"], "headings": e["headings"], "tables": e["tables"],
                "text": e["text"], "extracted_at": utc_now(), "manual_file": str(p.relative_to(ROOT)),
                "raw_sha256": sha256_bytes(b), "text_sha256": sha256_text(e["text"]), "acquisition": "manual_browser_save",
            })
        except Exception as ex:  # noqa: BLE001
            res["failed"].append({"file": str(p), "error": repr(ex)})
    return res
