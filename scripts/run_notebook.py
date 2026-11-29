"""Execute a notebook top-to-bottom in a fresh kernel and save outputs. Usage: python scripts/run_notebook.py notebooks/01_data_ingestion.ipynb"""
import sys
import nbformat
from nbclient import NotebookClient
from pathlib import Path

p = Path(sys.argv[1]).resolve()
nb = nbformat.read(p, as_version=4)
client = NotebookClient(nb, timeout=None, kernel_name="campus-rag", resources={"metadata": {"path": str(p.parent)}}, allow_errors=False)
try:
    client.execute()
    status = "PASS (executed without exception)"
except Exception as e:  # noqa: BLE001
    status = f"FAIL: {type(e).__name__}"
    nbformat.write(nb, p)
    print(status); print(str(e)[-3000:]); sys.exit(1)
nbformat.write(nb, p)
print(status)
