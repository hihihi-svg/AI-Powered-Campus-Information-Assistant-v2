import sys, sqlite3, json
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))

from src.common import ROOT, read_jsonl
from src.embeddings.cache import EmbeddingCache

chunks = list(read_jsonl(ROOT / 'data/chunks/campus_chunks.jsonl'))
total_chunks = len(chunks)
chunk_hashes = set(c['content_hash'] for c in chunks)
unique_chunk_hashes_count = len(chunk_hashes)

cache = EmbeddingCache()
conn = sqlite3.connect(str(cache.db_path))
cur = conn.cursor()
cur.execute("SELECT count(*), count(DISTINCT content_hash) FROM chunk_embeddings")
row = cur.fetchone()
cached_total = row[0]
cached_unique = row[1]

# Count dimensions
cur.execute("SELECT DISTINCT dimension, model_name FROM chunk_embeddings")
model_dims = cur.fetchall()

# Check coverage
cur.execute("SELECT content_hash FROM chunk_embeddings")
db_hashes = set(r[0] for r in cur.fetchall())
conn.close()

cached_in_corpus = chunk_hashes.intersection(db_hashes)
missing_in_corpus = chunk_hashes - db_hashes

# Check by source type
source_stats = {}
for c in chunks:
    stype = c['source_type']
    if stype not in source_stats:
        source_stats[stype] = {'total_chunks': 0, 'hashes': set()}
    source_stats[stype]['total_chunks'] += 1
    source_stats[stype]['hashes'].add(c['content_hash'])

res = {
    'total_chunks': total_chunks,
    'unique_chunk_hashes': unique_chunk_hashes_count,
    'db_cached_hashes_total': cached_total,
    'db_cached_unique': cached_unique,
    'model_dims': model_dims,
    'corpus_hashes_cached': len(cached_in_corpus),
    'corpus_hashes_missing': len(missing_in_corpus),
    'source_breakdown': {
        k: {
            'chunks': v['total_chunks'],
            'unique_hashes': len(v['hashes']),
            'cached_hashes': len(v['hashes'].intersection(db_hashes)),
            'coverage_pct': round(len(v['hashes'].intersection(db_hashes)) / len(v['hashes']) * 100, 2)
        } for k, v in source_stats.items()
    }
}
print(json.dumps(res, indent=2))
