import json
from pathlib import Path

notebooks = [
    'notebooks/01_data_ingestion.ipynb',
    'notebooks/02_data_cleaning_and_normalization.ipynb',
    'notebooks/03_intelligent_chunking.ipynb',
    'notebooks/04_embeddings_and_vector_store.ipynb',
    'notebooks/05_hybrid_retrieval_and_rag.ipynb'
]

summary = []
for nb_path in notebooks:
    p = Path(nb_path)
    if not p.exists():
        summary.append({'notebook': nb_path, 'exists': False})
        continue
    nb = json.load(open(p, encoding='utf-8'))
    code_cells = [c for c in nb['cells'] if c['cell_type'] == 'code']
    cells_with_outputs = [c for c in code_cells if len(c.get('outputs', [])) > 0]
    summary.append({
        'notebook': nb_path,
        'exists': True,
        'total_cells': len(nb['cells']),
        'code_cells': len(code_cells),
        'cells_with_outputs': len(cells_with_outputs),
        'fully_executed': len(code_cells) == len(cells_with_outputs)
    })

print(json.dumps(summary, indent=2))
