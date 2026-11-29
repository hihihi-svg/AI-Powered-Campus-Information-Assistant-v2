import sys, re
sys.path.insert(0, ".")
from pathlib import Path
from src.extraction.mhtml_reader import read_mhtml
from bs4 import BeautifulSoup

def skeleton(name, depth=3):
    pg = read_mhtml(Path("website pages") / name)
    s = BeautifulSoup(pg.html, "lxml")
    for t in s(["script", "style", "noscript", "svg"]):
        t.decompose()
    print("=====", name, pg.snapshot_url, "| total text:", len(s.get_text(" ", strip=True)))
    def walk(el, d):
        for c in el.children:
            if getattr(c, "name", None) is None:
                continue
            txt = len(c.get_text(" ", strip=True))
            if txt == 0:
                continue
            print("  " * d + f"<{c.name} id={c.get('id')} class={' '.join(c.get('class', []))[:60]}> textlen={txt}")
            if d < depth:
                walk(c, d + 1)
    walk(s.body, 0)

for n in sys.argv[1:]:
    skeleton(n)
