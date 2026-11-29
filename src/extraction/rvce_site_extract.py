"""Structured extraction of RVCE website pages saved as Chromium MHTML snapshots.

Design notes
- Main content = everything inside #page except header/footer/chat-widget/popups.
- DOM is rendered to Markdown-like text: headings -> '#', lists -> '- ', tables -> Markdown tables.
- Footer text is captured separately (site-wide contact block) instead of being repeated per page.
- Source URL is only ever taken from the snapshot metadata (never guessed from filenames).
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, NavigableString, Tag

HEADINGS = {f"h{i}": i for i in range(1, 7)}
BLOCK_TAGS = {
    "div", "section", "article", "aside", "main", "p", "ul", "ol", "li", "table", "thead", "tbody", "tr",
    "blockquote", "pre", "figure", "figcaption", "dl", "dt", "dd", "details", "summary", "address", "form",
    "h1", "h2", "h3", "h4", "h5", "h6", "hr", "br",
}
DROP_TAGS = ["script", "style", "noscript", "svg", "iframe", "template", "link", "meta", "button", "input",
             "select", "textarea", "nav"]
DROP_SELECTORS = [
    "header#masthead", "footer#colophon", ".footer-width-fixer", "#rvce-chatbot-root", ".rvce-chatbot-widget",
    "[data-elementor-type='popup']", ".elementor-popup-modal", ".cmplz-cookiebanner", "#cookie-law-info-bar",
    ".screen-reader-text", ".skip-link", ".bhf-hidden", ".elementor-hidden-desktop.elementor-hidden-tablet.elementor-hidden-mobile",
    "[aria-hidden='true'][class*='icon']",
]
DOC_EXT = re.compile(r"\.(pdf|docx?|xlsx?|pptx?|zip)(\?|#|$)", re.I)

DEPT_CODES = {
    "ae": "Aerospace Engineering",
    "ai_ml": "Artificial Intelligence and Machine Learning",
    "biotechnology": "Biotechnology",
    "chemical_engineering": "Chemical Engineering",
    "chemistry": "Chemistry",
    "civil_engineering": "Civil Engineering",
    "cse": "Computer Science and Engineering",
    "ece": "Electronics and Communication Engineering",
    "eee": "Electrical and Electronics Engineering",
    "eim": "Electronics and Instrumentation Engineering",
    "etc": "Electronics and Telecommunication Engineering",
    "iem": "Industrial Engineering and Management",
    "ise": "Information Science and Engineering",
    "maths": "Mathematics",
    "mca": "Master of Computer Applications",
    "me": "Mechanical Engineering",
    "physics": "Physics",
    "cs": "Computer Science and Design",
    "cd": "Computer Science and Design",
    "mba": "Management Studies",
}


def _clean_inline(s: str) -> str:
    s = s.replace("\u00a0", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", s).strip()


def _is_hidden(tag: Tag) -> bool:
    style = (tag.get("style") or "").replace(" ", "").lower()
    if "display:none" in style or "visibility:hidden" in style:
        return True
    if tag.has_attr("hidden"):
        return True
    return False


class _Renderer:
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.links: list[dict[str, str]] = []
        self.table_count = 0
        self.headings: list[dict[str, Any]] = []

    # -- inline text of an element, collecting links
    def inline(self, node) -> str:
        parts: list[str] = []
        for c in node.children:
            if isinstance(c, NavigableString):
                if c.__class__.__name__ in ("Comment", "Doctype", "CData", "ProcessingInstruction"):
                    continue
                parts.append(str(c))
            elif isinstance(c, Tag):
                if _is_hidden(c):
                    continue
                if c.name == "br":
                    parts.append(" ")
                elif c.name == "a":
                    txt = _clean_inline(self.inline(c))
                    href = (c.get("href") or "").strip()
                    if href and not href.startswith(("#", "javascript:", "mailto:", "tel:")):
                        full = urljoin(self.base_url, href)
                        self.links.append({"text": txt, "url": full})
                        host = urlparse(full).netloc.lower()
                        external = host and not host.endswith("rvce.edu.in")
                        if DOC_EXT.search(full) or external:
                            parts.append(f"{txt} ({full})" if txt else f"({full})")
                            continue
                    elif href.startswith("mailto:"):
                        parts.append(f"{txt} <{href[7:]}>" if txt and txt != href[7:] else href[7:])
                        continue
                    elif href.startswith("tel:"):
                        parts.append(f"{txt} ({href[4:]})" if txt and txt != href[4:] else href[4:])
                        continue
                    parts.append(txt)
                else:
                    parts.append(self.inline(c))
        return "".join(parts)

    def has_block_child(self, node: Tag) -> bool:
        return any(isinstance(c, Tag) and c.name in BLOCK_TAGS for c in node.children)

    def render_table(self, table: Tag) -> list[str]:
        rows: list[list[str]] = []
        for tr in table.find_all("tr"):
            # skip rows belonging to nested tables
            if tr.find_parent("table") is not table:
                continue
            cells = []
            for td in tr.find_all(["th", "td"], recursive=False):
                cells.append(_clean_inline(self.inline(td)).replace("|", "/"))
            if any(cells):
                rows.append(cells)
        if not rows:
            return []
        self.table_count += 1
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        header = rows[0]
        out = ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * width) + " |"]
        out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
        return ["", *out, ""]

    def render_list(self, lst: Tag, depth: int = 0) -> list[str]:
        out: list[str] = []
        ordered = lst.name == "ol"
        for i, li in enumerate(lst.find_all("li", recursive=False), start=1):
            if _is_hidden(li):
                continue
            bullet = f"{i}." if ordered else "-"
            # inline text excluding nested lists
            text_parts = []
            nested = []
            for c in li.children:
                if isinstance(c, Tag) and c.name in ("ul", "ol"):
                    nested.append(c)
                elif isinstance(c, Tag) and c.name in BLOCK_TAGS and c.name != "li":
                    text_parts.append(_clean_inline(" ".join(self.render_block(c))))
                elif isinstance(c, Tag):
                    text_parts.append(self.inline(c) if c.name != "a" else self.inline(_Wrap(c)))
                elif isinstance(c, NavigableString) and c.__class__.__name__ not in ("Comment",):
                    text_parts.append(str(c))
            line = _clean_inline(" ".join(t for t in text_parts if t))
            if line:
                out.append("  " * depth + f"{bullet} {line}")
            for n in nested:
                out += self.render_list(n, depth + 1)
        return out

    def render_block(self, node: Tag) -> list[str]:
        """Render a block element into a list of lines (paragraph breaks are empty lines)."""
        if not isinstance(node, Tag) or _is_hidden(node):
            return []
        name = node.name
        if name in HEADINGS:
            t = _clean_inline(self.inline(node))
            if not t:
                return []
            self.headings.append({"level": HEADINGS[name], "text": t})
            return ["", "#" * HEADINGS[name] + " " + t, ""]
        if name == "table":
            return self.render_table(node)
        if name in ("ul", "ol"):
            return ["", *self.render_list(node), ""]
        if name == "hr":
            return [""]
        if not self.has_block_child(node):
            t = _clean_inline(self.inline(node))
            return ["", t, ""] if t else []
        out: list[str] = []
        buf: list[str] = []

        def flush():
            t = _clean_inline("".join(buf))
            buf.clear()
            if t:
                out.extend(["", t, ""])

        for c in node.children:
            if isinstance(c, NavigableString):
                if c.__class__.__name__ in ("Comment", "Doctype"):
                    continue
                buf.append(str(c))
            elif isinstance(c, Tag):
                if _is_hidden(c):
                    continue
                if c.name in BLOCK_TAGS:
                    flush()
                    out.extend(self.render_block(c))
                else:
                    buf.append(self.inline(c) if c.name != "a" else self.inline(_Wrap(c)))
        flush()
        return out


class _Wrap:
    """Tiny adapter so inline() can process a single <a> tag as a node with children = [a]."""

    def __init__(self, tag: Tag):
        self.children = [tag]


def _collapse(lines: list[str]) -> str:
    text = "\n".join(lines)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    # merge duplicate consecutive lines (elementor often repeats responsive variants)
    out: list[str] = []
    for ln in text.split("\n"):
        if out and ln.strip() and ln.strip() == out[-1].strip():
            continue
        out.append(ln)
    return "\n".join(out).strip()


def extract_page(html: str, url: str | None) -> dict[str, Any]:
    soup = BeautifulSoup(html, "lxml")
    title = _clean_inline(soup.title.get_text(" ")) if soup.title else ""
    metas = {}
    for m in soup.find_all("meta"):
        k = m.get("name") or m.get("property")
        if k and m.get("content"):
            metas[k] = _clean_inline(m["content"])
    canonical_link = None
    cl = soup.find("link", rel="canonical")
    if cl and cl.get("href"):
        canonical_link = cl["href"]

    # footer / header text captured BEFORE removal (site-wide contact block)
    footer_texts = []
    for sel in (".footer-width-fixer", "footer#colophon"):
        for el in soup.select(sel):
            r = _Renderer(url or "")
            t = _collapse(r.render_block(el))
            if t:
                footer_texts.append(t)
    footer_text = "\n\n".join(dict.fromkeys(footer_texts))

    for t in soup(DROP_TAGS):
        t.decompose()
    for sel in DROP_SELECTORS:
        for el in soup.select(sel):
            el.decompose()

    root = soup.select_one("#page") or soup.body or soup
    r = _Renderer(url or "")
    # elementor content can sit directly under #page
    lines = r.render_block(root)
    text = _collapse(lines)
    return {
        "title": title,
        "meta_description": metas.get("description") or metas.get("og:description"),
        "og_title": metas.get("og:title"),
        "canonical_link": canonical_link,
        "text": text,
        "headings": r.headings,
        "table_count": r.table_count,
        "links": r.links,
        "footer_text": footer_text,
    }


def classify_url(url: str | None) -> dict[str, Any]:
    """Derive structural hints from the URL path (department code, section)."""
    if not url:
        return {"department_code": None, "department_name": None, "section": None, "path": None}
    p = urlparse(url)
    parts = [x for x in p.path.split("/") if x]
    dept_code = None
    section = None
    if len(parts) >= 2 and parts[0] == "department":
        dept_code = parts[1]
        section = parts[2] if len(parts) > 2 else "department_home"
    elif parts:
        section = parts[0]
    else:
        section = "home"
    return {
        "department_code": dept_code,
        "department_name": DEPT_CODES.get(dept_code) if dept_code else None,
        "section": section,
        "path": p.path or "/",
    }


def categorize(url: str | None, title: str) -> tuple[str, str]:
    """Map a page onto the existing canonical category vocabulary."""
    s = ((url or "") + " " + title).lower()
    rules = [
        (("placement", "training"), ("placements", "website_placement_page")),
        (("admission",), ("admissions", "website_admission_page")),
        (("circular",), ("academics", "website_circular_page")),
        (("exam", "academics_and_examinations", "academic_planning", "acadamic_planning", "academic planning", "syllabus"), ("academics", "website_academic_page")),
        (("faculty",), ("faculty", "website_faculty_page")),
        (("research", "consulting"), ("research", "website_research_page")),
        (("facilit", "auditorium", "sports", "hostel", "library"), ("facilities", "website_facilities_page")),
        (("alumni",), ("student_services", "website_alumni_page")),
        (("campus_diaries", "student life", "campus diaries"), ("student_life", "website_student_life_page")),
        (("statutory", "approval", "committee", "anti-ragging", "antiragging"), ("institutional", "website_statutory_page")),
        (("about", "department"), ("departments", "website_department_page")),
    ]
    for keys, val in rules:
        if any(k in s for k in keys):
            return val
    return ("institutional", "website_general_page")
