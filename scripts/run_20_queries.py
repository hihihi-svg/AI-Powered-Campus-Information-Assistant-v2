import sys, json, time
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))

from src.retrieval.hybrid import HybridRetriever

queries = [
    # 1. Placement eligibility & company details
    ('PhonePe placement eligibility criteria and technical interview rounds', {'source_type': 'website_third_party'}),
    ('What are the interview questions asked by Cisco for software roles?', {'source_type': 'website_third_party'}),
    ('Atlassian recruitment pattern and coding test rounds', {'source_type': 'website_third_party'}),
    ('Oracle selection process and required CGPA criteria', None),
    
    # 2. Placement offers and packages
    ('Which student received the highest package in CSE 2027 batch?', {'placement_year': 2027}),
    ('What is the package offered by Texas Instruments for ECE students?', None),
    ('List of companies offering more than 20 LPA in 2027 placements', {'placement_year': 2027}),
    ('Offers made in Information Science and Engineering branch', {'department': 'ISE'}),
    
    # 3. Academic information
    ('Fastrack examination timetable and registration guidelines', {'source_type': 'pdf'}),
    ('Grading system and SGPA CGPA calculation academic regulations', {'source_type': 'pdf'}),
    ('Autonomous curriculum structure and credit requirements for BE degree', None),
    
    # 4. Fees and circulars
    ('What are the annual tuition fees for first year BE under government quota?', None),
    ('Fee payment extension circular and last date notification', {'source_type': 'pdf'}),
    ('Management quota fee structure for Computer Science Engineering', None),
    
    # 5. Email & Attachment based
    ('Google Classroom assignment submission deadline notification', {'source_type': 'email'}),
    ('Placement registration form link sent by placement cell email', {'source_type': 'email'}),
    ('Spreadsheet of short-listed students for interview round', {'source_type': 'email_attachment'}),
    ('Circular regarding holiday on account of festival', {'source_type': 'email'}),
    
    # 6. Exact acronyms & semantic matching & thread expansion
    ('ECE department faculty coordinator for internship circular', None),
    ('Inquiry about semester grade card issuance and reply thread', {'source_type': 'email'})
]

retriever = HybridRetriever()
results_log = []

for idx, (q, filts) in enumerate(queries, start=1):
    t0 = time.time()
    hits = retriever.retrieve(query=q, top_k=3, filters=filts, expand_threads=True)
    latency = (time.time() - t0) * 1000
    
    formatted_hits = []
    for h in hits:
        c = h.get('chunk', {})
        formatted_hits.append({
            'chunk_id': h.get('chunk_id'),
            'score': round(h.get('score', 0.0), 6),
            'matched_methods': h.get('matched_methods', []),
            'source_type': c.get('source_type'),
            'document_id': c.get('document_id'),
            'title': c.get('title'),
            'preview': c.get('text', '')[:160].replace('\n', ' ')
        })
    results_log.append({
        'query_id': idx,
        'query': q,
        'filters': filts,
        'latency_ms': round(latency, 2),
        'hits': formatted_hits
    })

print(json.dumps(results_log, indent=2))
with open('data/reports/audit_20_queries.json', 'w', encoding='utf-8') as f:
    json.dump(results_log, f, indent=2)
