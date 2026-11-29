import sys
sys.path.insert(0, ".")
from pathlib import Path
from src.extraction.mhtml_reader import read_mhtml
from src.extraction.rvce_site_extract import extract_page

limit = int(sys.argv[1])
for n in sys.argv[2:]:
    pg = read_mhtml(Path("website pages") / n)
    d = extract_page(pg.html, pg.snapshot_url)
    print("=" * 100)
    print(n, pg.snapshot_url, "| title:", d["title"], "| chars:", len(d["text"]), "| tables:", d["table_count"], "| headings:", len(d["headings"]), "| links:", len(d["links"]))
    print(d["text"][:limit])
    print("--- FOOTER ---")
    print(d["footer_text"][:600])
