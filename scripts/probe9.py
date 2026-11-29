import sys, time
sys.path.insert(0, '.')
import fitz, numpy as np
from rapidocr_onnxruntime import RapidOCR
doc = fitz.open('data/raw/pdfs/1ST-YEAR-BE-PROGRAM-MANAGEMENT-QUOTA-ADMISSION-2026-27.pdf')
pix = doc[0].get_pixmap(dpi=200, colorspace=fitz.csRGB, alpha=False)
img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
def show(tag, eng, **kw):
    t = time.time()
    try:
        res, _ = eng(img, **kw)
    except Exception as e:
        print(tag, 'ERR', repr(e)[:300]); return
    print('==', tag, f'{time.time()-t:.1f}s', len(res))
    print(' | '.join(r[1] for r in res[:14])[:700])
show('default', RapidOCR())
try:
    show('en_rec', RapidOCR(rec_model_path='models/en_PP-OCRv3_rec_infer.onnx'))
except Exception as e:
    print('en_rec init ERR', repr(e)[:300])
try:
    show('wordbox', RapidOCR(), return_word_box=True)
except Exception as e:
    print('wordbox ERR', repr(e)[:300])
