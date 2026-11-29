import sys, time, json
sys.path.insert(0, ".")
from pathlib import Path
from collections import Counter
from urllib.parse import urlparse
from src.extraction.mhtml_reader import read_mhtml
from bs4 import BeautifulSoup

t = time.time()
rows = []
for p in sorted(Path("website pages").glob("*.mhtml")):
    pg = read_mhtml(p)
    title = None
    if pg.html:
        s = BeautifulSoup(pg.html, "lxml")
        title = s.title.get_text(strip=True) if s.title else None
    rows.append({"file": p.name, "url": pg.snapshot_url, "frame": pg.frame_url, "err": pg.error,
                 "len": len(pg.html or ""), "title": title})
print("elapsed", round(time.time() - t, 1), "files", len(rows))
print(Counter(urlparse(r["url"] or "").netloc for r in rows))
print("errors:", [(r["file"], r["err"]) for r in rows if r["err"]])
print("no url:", [r["file"] for r in rows if not r["url"]])
print("url!=frame:", sum(1 for r in rows if r["url"] != r["frame"]))
uc = Counter(r["url"] for r in rows)
print("dup urls:", sum(1 for c in uc.values() if c > 1))
Path("data/reports").mkdir(exist_ok=True)
json.dump(rows, open("data/reports/_mhtml_probe.json", "w", encoding="utf-8"), indent=1)
for r in rows:
    print(r["url"], "|", (r["title"] or "")[:50], "|", r["len"])
