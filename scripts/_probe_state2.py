import json
st = json.load(open("data/reports/_rvce_website_run.json", encoding="utf-8"))
e = st["extract"]
for k, v in e.items():
    if k in ("duplicate_log", "cross_url_duplicates"):
        print(k, len(v))
        continue
    s = json.dumps(v, ensure_ascii=False)
    print(k, ":", s[:700])
print(json.dumps(e["cross_url_duplicates"][:8], indent=0)[:1500])
