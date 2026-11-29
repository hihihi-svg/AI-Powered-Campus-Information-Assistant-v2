import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))

from src.common import ROOT, read_jsonl
from src.embeddings.cache import EmbeddingCache

chunks = list(read_jsonl(ROOT / 'data/chunks/campus_chunks.jsonl'))
primary = [c for c in chunks if c['source_type'] != 'email_attachment']
att = [c for c in chunks if c['source_type'] == 'email_attachment' and c['chunk_index'] <= 3]
init = primary + att

cache = EmbeddingCache()
unique_hashes = set(c['content_hash'] for c in init)

cached = 0
for h in unique_hashes:
    if cache.get(h) is not None:
        cached += 1

print(f"Total chunks in init: {len(init)}")
print(f"Unique hashes in init: {len(unique_hashes)}")
print(f"Already cached: {cached}")
print(f"Remaining to compute: {len(unique_hashes) - cached}")
