from src.retrieval.hybrid import HybridRetriever
r = HybridRetriever()
print('Corpus size:', len(r.chunks))
queries = [
    'Who is the principal of RVCE?',
    'What are the placement statistics at RVCE?',
    'What are the eligibility criteria for B.E. admissions at RVCE?',
]
for q in queries:
    res = r.retrieve(q, top_k=3)
    print('='*70)
    print('QUERY:', q)
    for hit in res:
        c = hit['chunk']
        stype = c.get('source_type')
        title = c.get('title')
        score = hit['score']
        text = (c.get('content') or c.get('text') or '')[:140].replace('\n', ' ')
        print(f"  [{stype}] (Score: {score:.4f}) {title}")
        print(f"    Excerpt: {text}")
r.vector_store.close()
