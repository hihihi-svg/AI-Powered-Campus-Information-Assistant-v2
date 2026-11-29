import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from src.common import ROOT, read_jsonl

chunks = list(read_jsonl(ROOT / 'data/chunks/campus_chunks.jsonl'))
primary = [c for c in chunks if c['source_type'] != 'email_attachment']
att_1 = [c for c in chunks if c['source_type'] == 'email_attachment' and c['chunk_index'] == 1]
print('Primary chunks:', len(primary))
print('Attachment chunk_index=1 count:', len(att_1))
print('Unique docs in primary + att_1:', len(set(c['document_id'] for c in primary + att_1)))
