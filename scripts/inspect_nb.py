import json
nb = json.load(open('notebooks/04_embeddings_and_vector_store.ipynb', encoding='utf-8'))
for i, c in enumerate(nb['cells']):
    if c['cell_type'] == 'code':
        outs = c.get('outputs', [])
        exec_count = c.get('execution_count')
        print(f"Cell {i}: exec_count={exec_count}, outputs={len(outs)}")
