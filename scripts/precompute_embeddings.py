import sys, time
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))

from src.common import ROOT, read_jsonl
from src.embeddings.cache import EmbeddingCache
from src.embeddings.embedder import EmbeddingEngine

chunks = list(read_jsonl(ROOT / 'data/chunks/campus_chunks.jsonl'))
primary = [c for c in chunks if c['source_type'] != 'email_attachment']
att = [c for c in chunks if c['source_type'] == 'email_attachment' and c['chunk_index'] <= 3]
init = primary + att

embedder = EmbeddingEngine()
print(f'Starting embedding resolution for {len(init)} chunks...')
t0 = time.time()
last_time = time.time()

def cb(done, total):
    global last_time
    now = time.time()
    if now - last_time > 15 or done == total:
        rate = done / max(now - t0, 0.001)
        pct = (done / max(total, 1)) * 100
        print(f'Progress: {done}/{total} ({pct:.1f}%) | {rate:.1f} chunks/s | Elapsed: {now - t0:.1f}s')
        last_time = now

vectors, stats = embedder.embed_chunks(init, on_progress=cb)
print('Done!')
print(stats)
