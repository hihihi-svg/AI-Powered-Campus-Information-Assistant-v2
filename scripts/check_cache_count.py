import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
from src.embeddings.cache import EmbeddingCache
print('Current cache count:', EmbeddingCache().count())
