import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))

from src.common import ROOT, read_jsonl
from src.embeddings.cache import EmbeddingCache
from src.embeddings.vector_store import QdrantVectorStore

chunks = list(read_jsonl(ROOT / 'data/chunks/campus_chunks.jsonl'))
att_chunks = [c for c in chunks if c['source_type'] == 'email_attachment']
total_att = len(att_chunks)
unique_hashes = set(c['content_hash'] for c in att_chunks)

cache = EmbeddingCache()
cached_hashes = sum(1 for h in unique_hashes if cache.get(h) is not None)

vstore = QdrantVectorStore()
total_qdrant = vstore.count()

client = vstore.client
col = vstore.collection_name
offset = None
indexed_chunk_ids = set()
while True:
    records, offset = client.scroll(col, limit=1000, offset=offset, with_payload=['chunk_id', 'source_type'])
    if not records:
        break
    for r in records:
        if r.payload and r.payload.get('source_type') == 'email_attachment':
            indexed_chunk_ids.add(r.payload.get('chunk_id'))
    if offset is None:
        break

unindexed = total_att - len(indexed_chunk_ids)

print(f'Total email_attachment chunks: {total_att}')
print(f'Unique content hashes in attachments: {len(unique_hashes)}')
print(f'Cached hashes among attachments: {cached_hashes}')
print(f'Total current points in Qdrant: {total_qdrant}')
print(f'Indexed attachment chunks in Qdrant: {len(indexed_chunk_ids)}')
print(f'Unindexed attachment chunks in corpus: {unindexed}')
