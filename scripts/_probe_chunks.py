import json
from src.common import read_jsonl
new = set(json.load(open("data/reports/_rvce_website_run.json", encoding="utf-8"))["chunk"]["new_chunk_ids"])
rows = [c for c in read_jsonl("data/chunks/campus_chunks.jsonl") if c["chunk_id"] in new]
for c in rows:
    if c["token_count"] < 40 or c["token_count"] > 600:
        print(c["token_count"], c["chunk_id"], c["source_type"], c["total_chunks"], repr(c["content"][:200]))
