import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from src.common import ROOT, read_jsonl
from src.embeddings.cache import EmbeddingCache

chunks = list(read_jsonl(ROOT / 'data/chunks/campus_chunks.jsonl'))
primary = [c for c in chunks if c['source_type'] != 'email_attachment']
att_1 = [c for c in chunks if c['source_type'] == 'email_attachment' and c['chunk_index'] == 1]
t1 = primary + att_1

cache = EmbeddingCache()
unique_hashes = set(c['content_hash'] for c in t1)
cached = sum(1 for h in unique_hashes if cache.get(h) is not None)
print(f'Tier 1 chunks: {len(t1)}')
print(f'Tier 1 unique hashes: {len(unique_hashes)}')
print(f'Already cached for Tier 1: {cached}')
print(f'Remaining for Tier 1: {len(unique_hashes) - cached}')
