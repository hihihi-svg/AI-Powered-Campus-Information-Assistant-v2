import json, sys
from collections import Counter
sys.path.insert(0, '.')
from src.common import *
E = Path('data/extracted')
offs = [o['fields'] for o in read_jsonl(E / 'placement_offers.jsonl')]
for k in ['branch', 'batch', 'status', 'gender', 'offer_type', 'dream_category', 'location']:
    print(k, Counter(o.get(k) for o in offs).most_common(14))
print('ctc null', sum(o.get('ctc_lpa') is None for o in offs), 'companies', len({o['company'] for o in offs}))
print(offs[0])
lm = [r['raw'] for r in read_jsonl(E / 'lmpp_companies.jsonl')]
print('lmpp names dup', len(lm) - len({c['name'] for c in lm}), Counter(c['category'] for c in lm).most_common(8), Counter(c.get('placementVisitYear') for c in lm))
pg = list(read_jsonl(E / 'pdf_pages.jsonl'))
print(Counter(p['text_source'] for p in pg), Counter(p['status'] for p in pg))
for p in pg[:1] + pg[20:21]:
    print('----', p['file_name'], p['page_number'], len(p['text'])); print(p['text'][:700]); print('tables', len(p['tables']))
