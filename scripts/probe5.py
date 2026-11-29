import urllib.request as u, urllib.error, json
H = {'User-Agent': 'RVCE-Campus-KB-Bot/0.1', 'Accept': 'application/json'}
B = 'https://www.lastminuteplacementprep.in'
def get(p):
    r = u.urlopen(u.Request(B + p, headers=H), timeout=60); return json.loads(r.read())
c = get('/api/companies')
print(type(c), len(c))
first = c[0] if isinstance(c, list) else c
print(json.dumps(first, indent=1)[:2500])
from collections import Counter
keys = Counter(k for x in c for k in x)
print(keys)
print(get('/api/companies/names') if False else '')
cid = first.get('_id') or first.get('id')
for p in [f'/api/companies/{cid}', f'/api/companies/{first.get("name")}']:
    try:
        d = get(p); print('==', p, len(json.dumps(d))); print(json.dumps(d, indent=1)[:2500]); break
    except urllib.error.HTTPError as e:
        print('==', p, e.code, e.read()[:200])
