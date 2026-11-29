import sys, time, urllib.request, os
sys.path.insert(0, '.')
from pathlib import Path
os.makedirs('models', exist_ok=True)
cands = {
 'models/en_PP-OCRv3_rec_infer.onnx': 'https://huggingface.co/SWHL/RapidOCR/resolve/main/PP-OCRv3/en_PP-OCRv3_rec_infer.onnx',
}
for f, u in cands.items():
    if not Path(f).exists():
        try:
            urllib.request.urlretrieve(u, f); print('downloaded', f, Path(f).stat().st_size)
        except Exception as e:
            print('ERR', u, e)
import rapidocr_onnxruntime, inspect
from rapidocr_onnxruntime import RapidOCR
print(rapidocr_onnxruntime.__file__)
base = Path(rapidocr_onnxruntime.__file__).parent
print([p.name for p in (base / 'models').iterdir()])
print(open(base / 'config.yaml').read()[:1800])
