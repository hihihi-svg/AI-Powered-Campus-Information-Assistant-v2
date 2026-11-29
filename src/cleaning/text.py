"""Text cleaning. Non-destructive by design: callers keep the raw text; these functions only produce cleaned views."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_ZW = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
_QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " ", "\u2007": " ", "\u202f": " ",
                         "\u2002": " ", "\u2003": " ", "\u2009": " ", "\u2028": "\n", "\u2029": "\n\n"})


def normalize_unicode(t: str) -> str:
    """NFKC (ligatures, full-width forms, odd spaces) + curly quotes -> ASCII quotes. Dashes and currency symbols are kept."""
    t = unicodedata.normalize("NFKC", t)
    t = t.translate(_QUOTES)
    t = _ZW.sub("", t)
    t = _CTRL.sub("", t)
    return t.replace("\ufffd", "")


def normalize_whitespace(t: str) -> str:
    """Preserve paragraph boundaries and column structure; remove trailing/duplicated spacing."""
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    out = []
    for line in t.split("\n"):
        line = line.rstrip()
        if "\t" in line:                       # tabular line (e.g. spreadsheet attachments): keep columns, tidy edges
            line = re.sub(r"[ ]{2,}", " ", line)
        else:
            lead = len(line) - len(line.lstrip(" "))
            line = (" " * min(lead, 8)) + re.sub(r"[ ]{2,}", " ", line.lstrip(" "))
        out.append(line)
    t = "\n".join(out)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def dehyphenate(t: str) -> str:
    """Join words split by a hard line-break hyphen (letter-hyphen-newline-lowercase)."""
    return re.sub(r"(?<=[A-Za-z])-\n(?=[a-z])", "", t)


def clean_text(t: str, dehyph: bool = False) -> str:
    t = normalize_whitespace(normalize_unicode(t or ""))
    return dehyphenate(t) if dehyph else t


# ---------------------------------------------------------------- web boilerplate
def _is_menu_line(l: str) -> bool:
    w = l.split()
    return 0 < len(w) <= 4 and not re.search(r"[.!?:;,]$|\d{3,}", l)


def learn_boilerplate(page_texts: list[str], min_pages: int = 3, ratio: float = 0.4) -> set[str]:
    """Lines present in >= ratio of pages (needs >= min_pages pages) are site-wide boilerplate (nav/footer).
    Only exact repeated lines across *different pages* qualify; legit repeated facts inside one page are untouched."""
    if len(page_texts) < min_pages:
        return set()
    c = Counter()
    for t in page_texts:
        c.update({l.strip() for l in t.split("\n") if l.strip()})
    thr = max(2, int(ratio * len(page_texts)))
    return {l for l, n in c.items() if n >= thr and len(l) < 200}


def strip_web_boilerplate(text: str, boiler: set[str], run_len: int = 6) -> tuple[str, dict]:
    lines = text.split("\n")
    removed_b = 0
    kept = []
    for l in lines:
        if l.strip() in boiler:
            removed_b += 1
            continue
        kept.append(l)
    # runs of >= run_len consecutive short, punctuation-free lines are menus
    out, i, removed_m = [], 0, 0
    while i < len(kept):
        j = i
        while j < len(kept) and (_is_menu_line(kept[j].strip()) or not kept[j].strip()):
            j += 1
        nonblank = sum(1 for k in kept[i:j] if k.strip())
        if nonblank >= run_len:
            removed_m += nonblank
            i = j
            continue
        out.append(kept[i])
        i += 1
    return normalize_whitespace("\n".join(out)), {"boilerplate_lines_removed": removed_b, "menu_lines_removed": removed_m}


# ---------------------------------------------------------------- email
def html_to_text(html: str) -> str:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html or "", "lxml")
    for tag in soup(["script", "style", "head", "noscript"]):
        tag.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for blk in soup.find_all(["p", "div", "tr", "li", "h1", "h2", "h3", "h4", "table"]):
        blk.append("\n")
    return soup.get_text()


_ON_WROTE = re.compile(r"^\s*On .{5,200}(wrote|Ã©crit|schrieb):\s*$|^\s*On .{5,120}$", re.I)
_ORIG = re.compile(r"^\s*-{2,}\s*Original Message\s*-{2,}\s*$|^\s*_{5,}\s*$", re.I)
_FWD = re.compile(r"^\s*-{5,}\s*Forwarded message\s*-{5,}\s*$", re.I)
_HDR = re.compile(r"^\s*(From|Sent|Date|To|Subject|Cc):\s", re.I)


def split_quoted(body: str) -> dict:
    """Separate new text from quoted reply text and forwarded blocks.

    Rules (conservative):
      * '> ' prefixed runs are quoted; the run ends at the first non-'>' non-blank line.
      * 'On <date> ... wrote:' (or '-----Original Message-----') starts a tail quote that runs to the end of the message.
      * '---------- Forwarded message ---------' starts a forwarded block that runs to the end of the message.
    Every input line lands in exactly one of the three outputs (nothing is dropped), so the original is recoverable."""
    lines = body.split("\n")
    new, quoted, fwd = [], [], []
    mode = "new"          # new | quote_run | tail_quote | forwarded
    for idx, l in enumerate(lines):
        nxt = lines[idx + 1] if idx + 1 < len(lines) else ""
        if mode in ("tail_quote", "forwarded"):
            (quoted if mode == "tail_quote" else fwd).append(l)
            continue
        if _FWD.match(l):
            mode = "forwarded"; fwd.append(l); continue
        if _ORIG.match(l) or (_ON_WROTE.match(l) and (l.rstrip().endswith("wrote:") or nxt.lstrip().startswith(">"))):
            mode = "tail_quote"; quoted.append(l); continue
        if l.lstrip().startswith(">"):
            mode = "quote_run"; quoted.append(l); continue
        if mode == "quote_run" and not l.strip():
            quoted.append(l); continue
        mode = "new"
        new.append(l)
    return {"new_content": "\n".join(new).strip(), "quoted_content": "\n".join(quoted).strip(),
            "forwarded_content": "\n".join(fwd).strip(),
            "line_counts": {"new": len(new), "quoted": len(quoted), "forwarded": len(fwd), "total": len(lines)}}

