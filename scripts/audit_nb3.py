import json

nb = json.load(open('notebooks/03_chunking_and_context_construction.ipynb', encoding='utf-8'))
code_cells = [c for c in nb['cells'] if c['cell_type'] == 'code']
cells_with_outputs = [c for c in code_cells if len(c.get('outputs', [])) > 0]
t = len(nb['cells'])
c = len(code_cells)
o = len(cells_with_outputs)
print(f'Total: {t}, Code: {c}, With outputs: {o}')
