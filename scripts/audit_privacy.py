from pathlib import Path
import os

root = Path('.')
py_files = list(root.glob('src/**/*.py'))

network_imports = ['requests', 'httpx', 'urllib', 'aiohttp', 'openai', 'anthropic', 'google.generativeai', 'cohere']
found_calls = []

for p in py_files:
    text = p.read_text(encoding='utf-8')
    for pkg in network_imports:
        if f'import {pkg}' in text or f'from {pkg}' in text:
            found_calls.append((str(p), pkg))

print('Network imports in src/:', found_calls)

# Verify .gitignore covers private data
gitignore = Path('.gitignore').read_text(encoding='utf-8')
print('MBOX gitignored:', '*.mbox' in gitignore or 'All mail' in gitignore or 'data/raw/email' in gitignore)
print('Embeddings gitignored:', 'data/embeddings' in gitignore or 'data/vector_store' in gitignore)
