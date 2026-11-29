import json
rows = [json.loads(l) for l in open("data/extracted/rvce_website/pages.jsonl", encoding="utf-8") if l.strip()]
rows.sort(key=lambda r: len(r["content"]))
print("n", len(rows))
print("shortest:")
for r in rows[:12]:
    print(len(r["content"]), r["url"], "|", r["title"][:60])
print("longest:")
for r in rows[-6:]:
    print(len(r["content"]), r["url"], "|", r["title"][:60])
import sys
for r in rows:
    if r["url"].startswith("https://rvce.edu.in/?gad"):
        print(r["content"][:3500])
for r in rows:
    if "placement_and_training" in r["url"]:
        print("=====", r["url"]); print(r["content"][:2500])
