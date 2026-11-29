import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from src.common import ROOT, read_jsonl

chunks = list(read_jsonl(ROOT / 'data/chunks/campus_chunks.jsonl'))
from collections import Counter
print(Counter(c['source_type'] for c in chunks))
