import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
venv_site = ROOT / ".venv" / "Lib" / "site-packages"
if venv_site.exists():
    sys.path.insert(0, str(venv_site))
sys.path.insert(0, str(ROOT))
