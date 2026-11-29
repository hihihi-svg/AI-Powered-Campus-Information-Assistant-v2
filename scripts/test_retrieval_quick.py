import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))

from src.retrieval.hybrid import tokenize_for_bm25, BM25Retriever, ExactEntityMatcher, reciprocal_rank_fusion
from tests.test_retrieval import SAMPLE_CHUNKS, test_tokenize_for_bm25, test_bm25_retriever, test_exact_entity_matcher, test_reciprocal_rank_fusion

test_tokenize_for_bm25()
test_bm25_retriever()
test_exact_entity_matcher()
test_reciprocal_rank_fusion()
print('All 4 unit tests passed successfully!')
