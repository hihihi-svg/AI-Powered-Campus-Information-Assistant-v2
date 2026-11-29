import sys
sys.path.insert(0, '.')
from src.common import *
pg = list(read_jsonl(Path('data/extracted/pdf_pages.jsonl')))
for p in pg:
    print(p['file_name'][:34].ljust(34), p['page_number'], 'native', len(p['native_text'].strip()), 'plumb', len(p['plumber_text'].strip()), 'ocr', len(p['ocr_text'] or ''), 'conf', p['ocr_confidence'], 'imgs', p['image_count'], 'tbl', len(p['tables']))
p = pg[0]
print(repr(p['native_text'][:400])); print(repr(p['plumber_text'][:400])); print(repr(p['ocr_text'][:400]))
