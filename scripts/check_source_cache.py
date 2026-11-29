import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from src.common import ROOT, read_jsonl
from src.embeddings.cache import EmbeddingCache

chunks = list(read_jsonl(ROOT / 'data/chunks/campus_chunks.jsonl'))
cache = EmbeddingCache()

sources = ['placement_offers', 'website_third_party', 'pdf', 'email']
for s in sources:
    s_chunks = [c for c in chunks if c['source_type'] == s]
    hashes = set(c['content_hash'] for c in s_chunks)
    cached = sum(1 for h in hashes if cache.get(h) is not None)
    pct = (cached / len(hashes) * 100) if len(hashes) > 0 else 0
    print(f'{s}: {cached}/{len(hashes)} cached ({pct:.1f}%)')
