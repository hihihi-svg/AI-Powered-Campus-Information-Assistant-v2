"""Streaming MBOX parser (Gmail Takeout). Local-only; the MBOX is opened read-only and never modified.

One record per message, attachments saved to disk with sha256, attachment text extracted locally.
Threads reconstructed from X-GM-THRID, Message-ID / In-Reply-To / References (union-find).
"""
from __future__ import annotations

import io
import re
import zipfile
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from src.common import ROOT, get_logger, sha256_bytes, sha256_text, utc_now

log = get_logger("email")
FROM_LINE = re.compile(rb"^From \S+ +\w{3} +\w{3} +\d{1,2} +\d{2}:\d{2}:\d{2} +(?:[+-]\d{4} +)?\d{4}\r?\n?$")
SAFE = re.compile(r"[^A-Za-z0-9._\-]+")


def iter_raw_messages(mbox_path: Path):
    """Yield (index, byte_offset, raw_bytes) by streaming; no whole-file load."""
    idx, cur, start, off = 0, None, 0, 0
    prev_blank = True
    with open(mbox_path, "rb") as f:
        for line in f:
            if line.startswith(b"From ") and prev_blank and FROM_LINE.match(line):
                if cur is not None:
                    yield idx, start, b"".join(cur)
                    idx += 1
                cur, start = [], off
            elif cur is not None:
                cur.append(line)
            prev_blank = line in (b"\n", b"\r\n")
            off += len(line)
    if cur is not None:
        yield idx, start, b"".join(cur)


def count_separators(mbox_path: Path) -> int:
    """Independent count of message separators (used by validation)."""
    n, prev_blank = 0, True
    with open(mbox_path, "rb") as f:
        for line in f:
            if line.startswith(b"From ") and prev_blank and FROM_LINE.match(line):
                n += 1
            prev_blank = line in (b"\n", b"\r\n")
    return n


def _addrs(msg, name):
    try:
        vals = msg.get_all(name) or []
        return [{"name": n, "email": a} for n, a in getaddresses([str(v) for v in vals]) if a or n]
    except Exception as e:  # noqa: BLE001
        return [{"error": repr(e), "raw": [str(v) for v in (msg.get_all(name) or [])]}]


def _ids(v):
    return re.findall(r"<[^<>\s]+>", str(v)) if v else []


def _hdr(msg, name):
    try:
        v = msg.get(name)
        return None if v is None else str(v)
    except Exception as e:  # noqa: BLE001
        return f"<unparseable header: {e!r}>"


def extract_attachment_text(data: bytes, mime: str, fname: str, cfg: dict) -> tuple[str | None, str, str | None]:
    """Return (text, method, note). Local only."""
    ext = (fname or "").rsplit(".", 1)[-1].lower() if fname and "." in fname else ""
    try:
        if len(data) > cfg["attachment_text_max_bytes"]:
            return None, "skipped", f"larger than {cfg['attachment_text_max_bytes']} bytes"
        if mime == "application/pdf" or ext == "pdf":
            import fitz
            with fitz.open(stream=data, filetype="pdf") as d:
                parts = [f"[page {i + 1}]\n" + (p.get_text() or "") for i, p in enumerate(d)]
                txt = "\n".join(parts)
                scanned = sum(1 for p in d if len((p.get_text() or "").strip()) < 20)
            note = f"{scanned} page(s) without native text (OCR not run for attachments)" if scanned else None
            return txt, "pymupdf", note
        if ext == "docx":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                root = ET.fromstring(z.read("word/document.xml"))
            ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            paras = ["".join(t.text or "" for t in p.iter(ns + "t")) for p in root.iter(ns + "p")]
            return "\n".join(paras), "docx_xml", None
        if ext in ("xlsx", "xlsm"):
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            out = []
            for ws in wb.worksheets:
                out.append(f"[sheet {ws.title}]")
                for row in ws.iter_rows(values_only=True):
                    if any(c is not None for c in row):
                        out.append("\t".join("" if c is None else str(c) for c in row))
            return "\n".join(out), "openpyxl", None
        if ext == "pptx":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                out = []
                for n in sorted(x for x in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml", x)):
                    root = ET.fromstring(z.read(n))
                    out.append(f"[{n}] " + " ".join(t.text or "" for t in root.iter() if t.tag.endswith("}t")))
            return "\n".join(out), "pptx_xml", None
        if mime.startswith("text/") or ext in ("txt", "csv", "json", "xml", "html", "htm", "md", "ics", "vcf"):
            for enc in ("utf-8", "utf-16", "latin-1"):
                try:
                    return data.decode(enc), f"decode_{enc}", None
                except UnicodeDecodeError:
                    continue
        if mime.startswith("image/") and cfg.get("ocr_image_attachments"):
            import fitz
            from src.pdf.extract import ocr_pixmap
            r = ocr_pixmap(fitz.Pixmap(data))
            return r["text"], "rapidocr", f"confidence={r['confidence']}"
        if mime.startswith("image/"):
            return None, "not_attempted", "image attachment; OCR disabled in settings (email.ocr_image_attachments)"
        return None, "unsupported", f"no local extractor for {mime} / .{ext}"
    except Exception as e:  # noqa: BLE001
        return None, "failed", repr(e)


def parse_message(idx: int, offset: int, raw: bytes, cfg: dict, att_root: Path) -> tuple[dict, list[dict]]:
    mkey = f"email_{idx:05d}_{sha256_bytes(raw)[:10]}"
    rec = {"record_id": mkey, "mbox_index": idx, "mbox_offset": offset, "raw_bytes": len(raw),
           "raw_sha256": sha256_bytes(raw), "extracted_at": utc_now(), "warnings": [], "errors": []}
    atts = []
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw)
    except Exception as e:  # noqa: BLE001
        rec["errors"].append(f"parse failed: {e!r}")
        rec["parse_status"] = "FAILED"
        return rec, atts
    hdrs = {}
    for k in ("Message-ID", "In-Reply-To", "References", "Subject", "Date", "X-GM-THRID", "X-Gmail-Labels",
              "Return-Path", "Reply-To", "Content-Type", "Delivered-To", "Sender", "List-Id"):
        hdrs[k] = _hdr(msg, k)
    rec.update(
        message_id=(_ids(hdrs["Message-ID"]) or [hdrs["Message-ID"]])[0] if hdrs["Message-ID"] else None,
        gmail_thread_id=hdrs["X-GM-THRID"], gmail_labels=[x.strip() for x in (hdrs["X-Gmail-Labels"] or "").split(",") if x.strip()],
        in_reply_to=_ids(hdrs["In-Reply-To"]), references=_ids(hdrs["References"]),
        subject=hdrs["Subject"], date_header=hdrs["Date"],
        **{"from": _addrs(msg, "From"), "to": _addrs(msg, "To"), "cc": _addrs(msg, "Cc"), "bcc": _addrs(msg, "Bcc"),
           "reply_to": _addrs(msg, "Reply-To")},
        headers_raw={k: v for k, v in hdrs.items() if v is not None},
    )
    try:
        rec["date_iso"] = parsedate_to_datetime(hdrs["Date"]).isoformat() if hdrs["Date"] else None
    except Exception as e:  # noqa: BLE001
        rec["date_iso"] = None
        rec["warnings"].append(f"unparseable Date header: {hdrs['Date']!r}")
    if not rec["message_id"]:
        rec["warnings"].append("missing Message-ID")
    subj = (rec["subject"] or "").strip()
    rec["is_reply"] = bool(rec["in_reply_to"]) or bool(re.match(r"(?i)^\s*re\s*:", subj))
    rec["is_forward"] = bool(re.match(r"(?i)^\s*(fwd?|fw)\s*:", subj))

    plain, html = [], []
    n_att = 0
    for part in msg.walk():
        if part.is_multipart():
            continue
        ctype = part.get_content_type()
        fname = part.get_filename()
        disp = (part.get_content_disposition() or "")
        is_att = bool(fname) or disp == "attachment" or (disp == "inline" and not ctype.startswith("text/")) \
            or (not ctype.startswith("text/") and ctype != "message/delivery-status")
        if not is_att and ctype in ("text/plain", "text/html"):
            try:
                body = part.get_content()
            except Exception as e:  # noqa: BLE001
                rec["warnings"].append(f"body decode fallback ({ctype}): {e!r}")
                body = (part.get_payload(decode=True) or b"").decode("utf-8", errors="replace")
            (plain if ctype == "text/plain" else html).append(body)
            continue
        if not is_att:
            continue
        n_att += 1
        try:
            if ctype == "message/rfc822":
                inner = part.get_payload()
                data = b"".join(m.as_bytes() for m in inner) if isinstance(inner, list) else (part.get_payload(decode=True) or b"")
            else:
                data = part.get_payload(decode=True) or b""
        except Exception as e:  # noqa: BLE001
            data = b""
            rec["errors"].append(f"attachment {n_att} payload failed: {e!r}")
        fn = fname or f"attachment_{n_att}"
        aid = f"att_{mkey}_{n_att:02d}"
        a = {"attachment_id": aid, "email_record_id": mkey, "message_id": rec["message_id"], "index": n_att,
             "filename": fname, "mime_type": ctype, "disposition": disp or None, "content_id": part.get("Content-ID"),
             "size_bytes": len(data), "sha256": sha256_bytes(data), "saved_path": None, "extracted_at": utc_now()}
        if cfg["save_attachments"] and data:
            d = att_root / mkey
            d.mkdir(parents=True, exist_ok=True)
            fp = d / f"{n_att:02d}_{SAFE.sub('_', fn)[:120]}"
            fp.write_bytes(data)
            a["saved_path"] = str(fp.relative_to(ROOT))
        txt, meth, note = (None, "empty_payload", None) if not data else extract_attachment_text(data, ctype, fname or "", cfg)
        a.update(text=txt, text_method=meth, text_note=note, text_chars=len(txt) if txt else 0,
                 text_sha256=sha256_text(txt) if txt else None)
        atts.append(a)
    rec["body_text"] = "\n\n".join(plain) if plain else ""
    rec["body_html"] = "\n".join(html) if html else ""
    rec["has_text_body"] = bool(rec["body_text"].strip())
    rec["has_html_body"] = bool(rec["body_html"].strip())
    rec["attachment_ids"] = [a["attachment_id"] for a in atts]
    rec["parse_status"] = "OK" if not rec["errors"] else "PARTIAL"
    return rec, atts


def reconstruct_threads(emails: list[dict]) -> dict:
    """Union-find over Gmail thread id + Message-ID/In-Reply-To/References links. Adds thread fields in place."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    by_mid = {}
    for e in emails:
        k = e["record_id"]
        find(k)
        if e.get("message_id"):
            by_mid.setdefault(e["message_id"], []).append(k)
        if e.get("gmail_thread_id"):
            union(k, "gm:" + e["gmail_thread_id"])
    for e in emails:
        for ref in list(e.get("in_reply_to") or []) + list(e.get("references") or []):
            for tgt in by_mid.get(ref, []):
                union(e["record_id"], tgt)
    groups = {}
    for e in emails:
        groups.setdefault(find(e["record_id"]), []).append(e)
    threads = {}
    for gi, (root, members) in enumerate(sorted(groups.items(), key=lambda kv: min(m["mbox_index"] for m in kv[1]))):
        members.sort(key=lambda m: (m.get("date_iso") or "", m["mbox_index"]))
        gm = next((m["gmail_thread_id"] for m in members if m.get("gmail_thread_id")), None)
        tid = f"thread_gm_{gm}" if gm and len({m.get('gmail_thread_id') for m in members if m.get('gmail_thread_id')}) == 1 \
            else f"thread_{gi:05d}_{sha256_text(root)[:8]}"
        ids = {m["message_id"] for m in members if m.get("message_id")}
        for pos, m in enumerate(members):
            m["thread_id"] = tid
            m["thread_position"] = pos
            m["thread_size"] = len(members)
            m["parent_message_record_ids"] = [k for ref in (m.get("in_reply_to") or []) for k in by_mid.get(ref, []) if k != m["record_id"]]
            m["unresolved_references"] = [r for r in (m.get("in_reply_to") or []) + (m.get("references") or []) if r not in by_mid]
        threads[tid] = {"thread_id": tid, "message_record_ids": [m["record_id"] for m in members], "size": len(members),
                        "subjects": sorted({(m.get("subject") or "") for m in members}),
                        "first_date": members[0].get("date_iso"), "last_date": members[-1].get("date_iso")}
    return threads
