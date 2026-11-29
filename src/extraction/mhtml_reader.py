"""Fast reader for Chromium/Blink MHTML snapshots.

Only the primary text/html frame is decoded; embedded images/CSS are never loaded.
The original page URL is taken from the `Snapshot-Content-Location` header (or the
`Content-Location` of the main frame), never guessed from the filename.
"""
from __future__ import annotations

import quopri
import base64
import re
from dataclasses import dataclass
from pathlib import Path

_BOUNDARY_RE = re.compile(rb'boundary="?([^"\r\n;]+)"?', re.I)


@dataclass
class MhtmlPage:
    file_path: Path
    snapshot_url: str | None
    frame_url: str | None
    subject: str | None
    saved_date: str | None
    html: str | None
    error: str | None = None


def _decode_header_value(raw: bytes) -> str:
    return raw.decode("utf-8", "replace").strip()


def read_mhtml(path: Path, max_frame_bytes: int = 40 * 1024 * 1024) -> MhtmlPage:
    path = Path(path)
    try:
        with open(path, "rb") as f:
            head = f.read(65536)
            hdr_end = head.find(b"\r\n\r\n")
            sep = b"\r\n"
            if hdr_end < 0:
                hdr_end = head.find(b"\n\n")
                sep = b"\n"
            if hdr_end < 0:
                return MhtmlPage(path, None, None, None, None, None, "no MIME header end found")
            header_bytes = head[:hdr_end]
            # unfold headers
            header_text = re.sub(rb"\r?\n[ \t]+", b" ", header_bytes)
            hdrs: dict[str, str] = {}
            for line in header_text.splitlines():
                if b":" in line:
                    k, v = line.split(b":", 1)
                    hdrs[k.decode("latin-1").strip().lower()] = _decode_header_value(v)
            m = _BOUNDARY_RE.search(header_bytes)
            if not m:
                return MhtmlPage(path, hdrs.get("snapshot-content-location"), None, hdrs.get("subject"),
                                 hdrs.get("date"), None, "no multipart boundary")
            boundary = b"--" + m.group(1)
            f.seek(0)
            data = bytearray()
            html_part: bytes | None = None
            frame_hdrs: dict[str, str] = {}
            # read progressively until the first text/html part is complete
            while True:
                chunk = f.read(4 * 1024 * 1024)
                if not chunk:
                    break
                data.extend(chunk)
                parts = bytes(data).split(boundary)
                # parts[0] = preamble/header; parts[1..] actual parts; last may be incomplete
                complete = parts[1:-1] if len(parts) > 2 else []
                for part in complete:
                    ph_end = part.find(b"\r\n\r\n")
                    if ph_end < 0:
                        ph_end = part.find(b"\n\n")
                    if ph_end < 0:
                        continue
                    ph = part[:ph_end]
                    if re.search(rb"content-type:\s*text/html", ph, re.I):
                        html_part = part[ph_end:].lstrip(b"\r\n")
                        ph_unfold = re.sub(rb"\r?\n[ \t]+", b" ", ph)
                        for line in ph_unfold.splitlines():
                            if b":" in line:
                                k, v = line.split(b":", 1)
                                frame_hdrs[k.decode("latin-1").strip().lower()] = _decode_header_value(v)
                        break
                if html_part is not None or len(data) > max_frame_bytes:
                    break
            if html_part is None:
                return MhtmlPage(path, hdrs.get("snapshot-content-location"), None, hdrs.get("subject"),
                                 hdrs.get("date"), None, "no text/html part found")
            enc = frame_hdrs.get("content-transfer-encoding", "").lower()
            if enc == "quoted-printable":
                body = quopri.decodestring(html_part)
            elif enc == "base64":
                body = base64.b64decode(html_part)
            else:
                body = html_part
            cm = re.search(rb'charset=["\']?([A-Za-z0-9_\-]+)', html_part[:2000] if enc == "" else body[:4000], re.I)
            ct = frame_hdrs.get("content-type", "")
            cs = re.search(r"charset=([A-Za-z0-9_\-]+)", ct, re.I)
            charset = cs.group(1) if cs else (cm.group(1).decode() if cm else "utf-8")
            try:
                html = body.decode(charset, "replace")
            except LookupError:
                html = body.decode("utf-8", "replace")
            return MhtmlPage(path, hdrs.get("snapshot-content-location"), frame_hdrs.get("content-location"),
                             hdrs.get("subject"), hdrs.get("date"), html)
    except Exception as e:  # noqa: BLE001
        return MhtmlPage(path, None, None, None, None, None, f"{type(e).__name__}: {e}")
