"""PDF extraction: native text (PyMuPDF), second method (pdfplumber), tables, OCR for image-only pages, quality checks."""
from __future__ import annotations

import statistics
from pathlib import Path

from src.common import ROOT, get_logger, sha256_file, sha256_text, utc_now

log = get_logger("pdf")
_OCR = None


OCR_MODEL_URL = "https://huggingface.co/SWHL/RapidOCR/resolve/main/PP-OCRv3/en_PP-OCRv3_rec_infer.onnx"
OCR_MODEL_PATH = ROOT / "models" / "en_PP-OCRv3_rec_infer.onnx"
OCR_ENGINE = "rapidocr-onnxruntime(det=ch_PP-OCRv4, rec=en_PP-OCRv3)"


def ensure_ocr_model() -> Path:
    """Small (~9 MB) English recognition model. The bundled default (Chinese/English) model drops spaces and
    mis-spells English words (e.g. 'RVCollegeofEngineering'); the English model preserves them."""
    if not OCR_MODEL_PATH.exists():
        import urllib.request
        OCR_MODEL_PATH.parent.mkdir(exist_ok=True)
        urllib.request.urlretrieve(OCR_MODEL_URL, OCR_MODEL_PATH)
    return OCR_MODEL_PATH


def get_ocr():
    global _OCR
    if _OCR is None:
        from rapidocr_onnxruntime import RapidOCR
        _OCR = RapidOCR(rec_model_path=str(ensure_ocr_model()))
    return _OCR


def ocr_pixmap(pix) -> dict:
    import numpy as np
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if pix.n == 4:
        img = img[:, :, :3]
    res, _ = get_ocr()(img)
    if not res:
        return {"text": "", "confidence": None, "lines": 0}
    # res: [box, text, score]; order top-to-bottom, left-to-right using box top-left
    rows = sorted(res, key=lambda r: (round(r[0][0][1] / 12), r[0][0][0]))
    lines, cur, cur_y = [], [], None
    for box, txt, sc in rows:
        y = round(box[0][1] / 12)
        if cur_y is not None and y != cur_y:
            lines.append(" ".join(cur)); cur = []
        cur.append(txt); cur_y = y
    if cur:
        lines.append(" ".join(cur))
    conf = sum(float(r[2]) for r in res) / len(res)
    return {"text": "\n".join(lines), "confidence": round(conf, 4), "lines": len(res)}


def _blocks(page) -> list[dict]:
    """Structure-preserving blocks with heading heuristic from font size/boldness."""
    d = page.get_text("dict")
    sizes = []
    for b in d["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                if s["text"].strip():
                    sizes.append(s["size"])
    med = statistics.median(sizes) if sizes else 10
    out = []
    for b in d["blocks"]:
        if b["type"] != 0:
            continue
        lines, mx, bold, chars = [], 0, 0, 0
        for l in b["lines"]:
            t = "".join(s["text"] for s in l["spans"]).strip()
            if not t:
                continue
            lines.append(t)
            for s in l["spans"]:
                n = len(s["text"].strip())
                chars += n
                mx = max(mx, s["size"])
                if (s["flags"] & 16) or "bold" in s["font"].lower():
                    bold += n
        if not lines:
            continue
        text = "\n".join(lines)
        is_head = len(text) < 140 and (mx >= med * 1.15 or (bold >= 0.8 * max(chars, 1) and len(lines) <= 2))
        out.append({"type": "heading" if is_head else "paragraph", "text": text,
                    "font_size": round(mx, 1), "bbox": [round(x, 1) for x in b["bbox"]]})
    return out


def _tables_fitz(page) -> list[dict]:
    res = []
    try:
        for t in page.find_tables().tables:
            rows = t.extract()
            if rows and any(any(c for c in r if c) for r in rows):
                res.append({"method": "pymupdf.find_tables", "bbox": [round(x, 1) for x in t.bbox], "rows": rows})
    except Exception as e:  # noqa: BLE001
        res.append({"method": "pymupdf.find_tables", "error": repr(e)})
    return res


def _tables_plumber(plpage) -> list[dict]:
    res = []
    try:
        for t in plpage.extract_tables():
            if t and any(any(c for c in r if c) for r in t):
                res.append({"method": "pdfplumber", "rows": t})
    except Exception as e:  # noqa: BLE001
        res.append({"method": "pdfplumber", "error": repr(e)})
    return res


def quality(text: str) -> dict:
    n = len(text)
    if n == 0:
        return {"chars": 0, "printable_ratio": None, "replacement_char_ratio": None, "alpha_ratio": None, "long_token_ratio": None}
    printable = sum(ch.isprintable() or ch in "\n\t" for ch in text) / n
    return {"chars": n, "printable_ratio": round(printable, 4),
            "replacement_char_ratio": round(text.count("\ufffd") / n, 5),
            "alpha_ratio": round(sum(ch.isalpha() for ch in text) / n, 4),
            # words glued together (missing spaces) show up as very long alphabetic tokens
            "long_token_ratio": round(sum(1 for w in text.split() if len(w) > 25 and sum(c.isalpha() for c in w) > 20) / max(len(text.split()), 1), 4)}


def process_pdf(p: Path, cfg: dict, source_id: str) -> tuple[dict, list[dict]]:
    import fitz
    import pdfplumber

    doc_rec = {"source_id": source_id, "file_name": p.name, "path": str(p.relative_to(ROOT)), "bytes": p.stat().st_size,
               "sha256": sha256_file(p), "extracted_at": utc_now(), "status": None, "errors": []}
    pages_out = []
    try:
        doc = fitz.open(p)
    except Exception as e:  # noqa: BLE001
        doc_rec.update(status="FAILED", errors=[repr(e)], page_count=None)
        return doc_rec, pages_out
    doc_rec["page_count"] = doc.page_count
    doc_rec["metadata"] = doc.metadata
    doc_rec["is_encrypted"] = doc.is_encrypted
    try:
        pl = pdfplumber.open(p)
    except Exception as e:  # noqa: BLE001
        pl = None
        doc_rec["errors"].append(f"pdfplumber open failed: {e!r}")
    for i in range(doc.page_count):
        page = doc[i]
        rec = {"record_id": f"pdfpage_{doc_rec['sha256'][:12]}_{i + 1:04d}", "source_id": source_id, "file_name": p.name,
               "doc_sha256": doc_rec["sha256"], "page_number": i + 1, "page_count": doc.page_count,
               "methods": [], "errors": [], "warnings": []}
        try:
            native = page.get_text("text") or ""
            blocks = _blocks(page)
            imgs = page.get_images(full=True)
            rec.update(native_text=native, blocks=blocks, image_count=len(imgs),
                       width=round(page.rect.width, 1), height=round(page.rect.height, 1))
            rec["methods"].append("pymupdf_text")
        except Exception as e:  # noqa: BLE001
            native, blocks, imgs = "", [], []
            rec["errors"].append(f"pymupdf failed: {e!r}")
        plumber_text = ""
        tables = []
        if pl is not None:
            try:
                plp = pl.pages[i]
                plumber_text = plp.extract_text() or ""
                rec["methods"].append("pdfplumber_text")
                if cfg["table_extraction"]:
                    tables += _tables_plumber(plp)
            except Exception as e:  # noqa: BLE001
                rec["errors"].append(f"pdfplumber failed: {e!r}")
        if cfg["table_extraction"]:
            tables += _tables_fitz(page)
            rec["methods"].append("tables")
        rec["plumber_text"] = plumber_text
        rec["tables"] = tables
        nchars = len(native.strip())
        # OCR: image-only page, or very little native text on a page that contains images
        need_ocr = cfg["ocr_enabled"] and (nchars < cfg["min_native_chars_per_page"] or (imgs and nchars < 200))
        rec["ocr_attempted"] = bool(need_ocr)
        ocr = None
        if need_ocr:
            try:
                pix = page.get_pixmap(dpi=cfg["ocr_dpi"], colorspace=fitz.csRGB, alpha=False)
                ocr = ocr_pixmap(pix)
                rec["methods"].append("rapidocr")
                rec["ocr_engine"] = OCR_ENGINE
            except Exception as e:  # noqa: BLE001
                rec["errors"].append(f"ocr failed: {e!r}")
        rec["ocr_text"] = ocr["text"] if ocr else None
        rec["ocr_confidence"] = ocr["confidence"] if ocr else None
        # best text selection (all candidates retained in the record)
        if nchars >= cfg["min_native_chars_per_page"] and not (ocr and len(ocr["text"]) > 2 * nchars):
            best, bm = native, "native"
        elif ocr and ocr["text"].strip():
            best, bm = (native.strip() + "\n" + ocr["text"]).strip() if nchars else ocr["text"], ("native+ocr" if nchars else "ocr")
        elif plumber_text.strip():
            best, bm = plumber_text, "pdfplumber"
        else:
            best, bm = native, "none"
        rec["text"], rec["text_source"] = best, bm
        q = quality(best)
        rec["quality"] = q
        if plumber_text and native:
            a, b = len(native.strip()), len(plumber_text.strip())
            rec["method_agreement_ratio"] = round(min(a, b) / max(a, b), 3) if max(a, b) else None
            if rec["method_agreement_ratio"] is not None and rec["method_agreement_ratio"] < 0.6:
                rec["warnings"].append("native extractors disagree on text length")
        if rec["errors"] and not best.strip():
            status = "FAILED"
        elif not best.strip():
            status = "EMPTY"
            rec["warnings"].append("no text recovered from any method (possibly blank or image-only page)")
        elif bm in ("ocr", "native+ocr") and (rec["ocr_confidence"] or 0) < cfg["low_quality_ocr_confidence"]:
            status = "LOW_QUALITY"
        elif (q["replacement_char_ratio"] or 0) > 0.01 or (q["long_token_ratio"] or 0) > 0.03:
            status = "LOW_QUALITY"
        else:
            status = "OK"
        rec["status"] = status
        rec["content_sha256"] = sha256_text(best)
        pages_out.append(rec)
    if pl is not None:
        pl.close()
    doc.close()
    sts = [r["status"] for r in pages_out]
    doc_rec["status"] = "OK" if all(s == "OK" for s in sts) else ("FAILED" if all(s == "FAILED" for s in sts) else "PARTIAL")
    doc_rec["page_status_counts"] = {s: sts.count(s) for s in set(sts)}
    doc_rec["ocr_pages"] = sum(1 for r in pages_out if r["ocr_attempted"])
    return doc_rec, pages_out
