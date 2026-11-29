import sys, json, math
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))

from src.common import ROOT, read_jsonl
from src.embeddings.vector_store import QdrantVectorStore

vstore = QdrantVectorStore()
client = vstore.client
col_name = vstore.collection_name
col_info = client.get_collection(col_name)

points_count = col_info.points_count
config = client.get_collection(col_name).config
vector_dim = config.params.vectors.size
distance_metric = config.params.vectors.distance.name

# Scroll through points to verify no NaN, dimensions, duplicate IDs, and check coverage
limit = 1000
offset = None
total_scrolled = 0
nan_count = 0
invalid_dim_count = 0
point_ids = set()
indexed_doc_ids = set()
indexed_chunk_ids = set()
sources_in_qdrant = {}

while True:
    records, offset = client.scroll(
        collection_name=col_name,
        limit=limit,
        offset=offset,
        with_payload=True,
        with_vectors=True
    )
    if not records:
        break
    for r in records:
        total_scrolled += 1
        pid = str(r.id)
        if pid in point_ids:
            print(f'Duplicate point ID: {pid}')
        point_ids.add(pid)
        
        vec = r.vector
        if len(vec) != vector_dim:
            invalid_dim_count += 1
        if any(math.isnan(x) or math.isinf(x) for x in vec):
            nan_count += 1
            
        payload = r.payload or {}
        cid = payload.get('chunk_id')
        did = payload.get('document_id')
        stype = payload.get('source_type', 'unknown')
        if cid:
            indexed_chunk_ids.add(cid)
        if did:
            indexed_doc_ids.add(did)
        sources_in_qdrant[stype] = sources_in_qdrant.get(stype, 0) + 1
        
    if offset is None:
        break

# Compare against canonical documents
canonical_docs = list(read_jsonl(ROOT / 'data/canonical/campus_knowledge.jsonl'))
canonical_doc_ids = set(d['document_id'] for d in canonical_docs)
covered_canonical_docs = canonical_doc_ids.intersection(indexed_doc_ids)

qdrant_audit = {
    'collection_name': col_name,
    'vector_dimension': vector_dim,
    'distance_metric': distance_metric,
    'reported_points_count': points_count,
    'scrolled_points_count': total_scrolled,
    'unique_point_ids': len(point_ids),
    'nan_or_inf_vectors': nan_count,
    'invalid_dimension_vectors': invalid_dim_count,
    'sources_point_distribution': sources_in_qdrant,
    'indexed_chunks_count': len(indexed_chunk_ids),
    'total_canonical_documents': len(canonical_docs),
    'covered_canonical_documents': len(covered_canonical_docs),
    'coverage_percentage': round(len(covered_canonical_docs) / len(canonical_docs) * 100, 2)
}
print(json.dumps(qdrant_audit, indent=2))
