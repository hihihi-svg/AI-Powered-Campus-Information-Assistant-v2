import json, sys
from collections import Counter
sys.path.insert(0, ".")
c = Counter(); ex = None
for l in open("data/canonical/campus_knowledge.jsonl", encoding="utf-8"):
    r = json.loads(l)
    c[(r["source_type"], r["source_authority"])] += 1
    if r["source_type"] == "website" and ex is None:
        ex = r
print(c)
print(json.dumps(ex, indent=1)[:1500] if ex else "no website records")
n = sum(1 for _ in open("data/chunks/campus_chunks.jsonl", encoding="utf-8"))
print("chunks", n)
k = json.loads(open("data/chunks/campus_chunks.jsonl", encoding="utf-8").readline())
print(list(k.keys()))
import sqlite3
con = sqlite3.connect("data/embeddings/cache/embedding_cache.db")
print([r[0] for r in con.execute("select name from sqlite_master")])
for t in [r[0] for r in con.execute("select name from sqlite_master where type='table'")]:
    print(t, con.execute(f"select count(*) from {t}").fetchone())
