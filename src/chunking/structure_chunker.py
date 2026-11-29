"""Structure-aware chunking for campus knowledge documents:
- Placement records: atomic preservation of offers with all fields intact
- PDFs: page-aware chunking, respects tables and paragraph boundaries
- Emails: preserves subject/sender context header across chunks, respects thread structure
- Attachments: preserves sheet/slide/file metadata
- LMPP company profiles: preserves company attributes and roles
- Exact metadata preservation and token tracking
"""
from __future__ import annotations

import re
from typing import Any
from src.common import sha256_text
from src.context.budget import TokenizerManager

class StructureAwareChunker:
    def __init__(
        self,
        target_chunk_tokens: int = 450,
        max_chunk_tokens: int = 600,
        overlap_tokens: int = 60,
        tokenizer: TokenizerManager | None = None
    ):
        self.target_tokens = target_chunk_tokens
        self.max_tokens = max_chunk_tokens
        self.overlap_tokens = overlap_tokens
        self.tokenizer = tokenizer or TokenizerManager()

    def chunk_document(self, doc: dict[str, Any]) -> list[dict[str, Any]]:
        stype = doc.get("source_type")
        section_map: list[list[str]] | None = None
        raw_content = doc.get("content", "").strip()
        if not raw_content:
            raw_content = f"[{doc.get('title', 'Untitled Document')} - No content available]"

        # 1. Placement Offers: Atomic records (never split an offer)
        if stype == "placement_offers":
            chunks_text = [raw_content]

        # 2. PDF Pages: Page-aware chunking
        elif stype == "pdf":
            chunks_text = self._chunk_pdf_page(raw_content, doc)

        # 3. Emails: Header-preserving chunking
        elif stype == "email":
            chunks_text = self._chunk_email(raw_content, doc)

        # 4. Email Attachments: Structure-preserving
        elif stype == "email_attachment":
            chunks_text = self._chunk_attachment(raw_content, doc)

        # 5. RVCE official website pages: heading/table-aware chunking
        elif stype == "rvce_website":
            chunks_text, section_map = self._chunk_website(raw_content, doc)

        # 6. LMPP Companies & other web pages
        else:
            chunks_text = self._chunk_text_blocks(raw_content)

        # Construct final chunk objects with complete metadata
        total = len(chunks_text)
        out_chunks = []
        for idx, text in enumerate(chunks_text):
            tok_res = self.tokenizer.count_tokens(text)
            chash = sha256_text(text)
            cid = f"chk_{doc['document_id']}_{idx+1:03d}"
            
            chunk_obj = {
                "chunk_id": cid,
                "document_id": doc["document_id"],
                "source_id": doc["source_id"],
                "source_type": doc["source_type"],
                "source_url": doc.get("source_url"),
                "title": doc.get("title", ""),
                "category": doc.get("category", ""),
                "academic_year": doc.get("academic_year"),
                "placement_year": doc.get("placement_year"),
                "department": doc.get("department"),
                "page_number": doc.get("page_number"),
                "email_thread_id": doc.get("email_thread_id"),
                "parent_document_id": doc.get("parent_document_id"),
                "related_document_ids": doc.get("related_document_ids", []),
                "chunk_index": idx + 1,
                "total_chunks": total,
                "content": text,
                "content_hash": chash,
                "token_count": tok_res.tokens,
                "is_token_count_estimate": tok_res.is_estimate,
                "metadata": {
                    **doc.get("metadata", {}),
                    "is_atomic": total == 1,
                    "has_overlap": idx > 0 and self.overlap_tokens > 0 and stype != "rvce_website",
                }
            }
            if section_map is not None:
                chunk_obj["metadata"]["page_title"] = doc.get("title", "")
                chunk_obj["metadata"]["section_headings"] = section_map[idx]
            out_chunks.append(chunk_obj)

        return out_chunks

    def _chunk_pdf_page(self, text: str, doc: dict) -> list[str]:
        tok = self.tokenizer.count_tokens(text)
        if tok.tokens <= self.max_tokens:
            return [text]

        # Break along paragraphs or tables
        paragraphs = re.split(r"\n\s*\n", text)
        return self._pack_paragraphs(
            paragraphs,
            header=f"[{doc.get('title', 'Document')} | Page {doc.get('page_number', 1)}]\n"
        )

    def _chunk_email(self, text: str, doc: dict) -> list[str]:
        # Build canonical email context header
        from_meta = doc.get("metadata", {}).get("from", [])
        from_str = ", ".join(f"{a.get('name', '')} <{a.get('email', '')}>".strip() for a in from_meta if isinstance(a, dict)) if from_meta else "Unknown"
        header_block = f"Subject: {doc.get('title')}\nFrom: {from_str}\nDate: {doc.get('created_at') or 'Unknown'}\n\n"

        tok = self.tokenizer.count_tokens(text)
        if tok.tokens <= self.max_tokens:
            # Ensure header block is present in single chunk
            if not text.startswith("Subject:"):
                return [header_block + text]
            return [text]

        # Strip initial header lines from text before splitting body paragraphs
        lines = text.split("\n")
        body_start = 0
        for i, l in enumerate(lines[:10]):
            l_strip = l.strip()
            if any(l_strip.startswith(p) for p in ("Subject:", "From:", "Date:", "Attachments:", "Thread:")):
                body_start = i + 1
            elif not l_strip:
                body_start = i + 1
            else:
                break

        body_text = "\n".join(lines[body_start:]).strip()
        paragraphs = re.split(r"\n\s*\n", body_text)
        return self._pack_paragraphs(paragraphs, header=header_block)

    def _chunk_attachment(self, text: str, doc: dict) -> list[str]:
        tok = self.tokenizer.count_tokens(text)
        if tok.tokens <= self.max_tokens:
            return [text]

        # Check for sheet/slide boundaries
        if "\n[sheet " in text or text.startswith("[sheet "):
            sections = re.split(r"(?=\[sheet [^\]]+\])", text)
        elif "\n[ppt/slides/" in text or text.startswith("[ppt/slides/"):
            sections = re.split(r"(?=\[ppt/slides/[^\]]+\])", text)
        else:
            sections = re.split(r"\n\s*\n", text)

        return self._pack_paragraphs(
            sections,
            header=f"[{doc.get('title', 'Attachment')}]\n"
        )

    # ------------------------------------------------------------------ RVCE website pages
    @staticmethod
    def _website_units(text: str) -> list[dict[str, Any]]:
        """Split Markdown-like page text into units (paragraph / list / table) tagged with their heading path."""
        units: list[dict[str, Any]] = []
        stack: list[tuple[int, str]] = []
        pending_heading_lines: list[str] = []
        block: list[str] = []

        def heading_path() -> str:
            return " > ".join(h for _, h in stack)

        def flush_block():
            nonlocal block, pending_heading_lines
            if not block:
                return
            is_table = block[0].lstrip().startswith("|")
            body = "\n".join(block).strip()
            block = []
            if not body:
                return
            if pending_heading_lines and not is_table:
                body = "\n".join(pending_heading_lines) + "\n\n" + body
                pending_heading_lines = []
            elif pending_heading_lines and is_table:
                body = "\n".join(pending_heading_lines) + "\n\n" + body
                pending_heading_lines = []
            units.append({"text": body, "table": is_table, "path": heading_path()})

        for line in text.split("\n"):
            s = line.rstrip()
            m = re.match(r"^(#{1,6})\s+(.*)$", s)
            if m:
                flush_block()
                level = len(m.group(1))
                while stack and stack[-1][0] >= level:
                    stack.pop()
                stack.append((level, m.group(2).strip()))
                pending_heading_lines.append(s)
                continue
            if not s.strip():
                flush_block()
                continue
            # a table starts a new block, and ends the previous non-table block
            if block and (block[0].lstrip().startswith("|")) != s.lstrip().startswith("|"):
                flush_block()
            block.append(s)
        flush_block()
        if pending_heading_lines:  # trailing headings without content
            units.append({"text": "\n".join(pending_heading_lines), "table": False, "path": heading_path()})
        return units

    def _split_table(self, table_text: str, budget: int) -> list[str]:
        """Split a Markdown table by rows, repeating the header row + separator in every part."""
        lines = [l for l in table_text.split("\n") if l.strip()]
        if len(lines) <= 2:
            return [table_text]
        header, sep, rows = lines[0], lines[1], lines[2:]
        head_tok = self.tokenizer.count_tokens(header + "\n" + sep).tokens
        parts, cur, cur_tok = [], [], head_tok
        for r in rows:
            r_tok = self.tokenizer.count_tokens(r).tokens
            if cur and cur_tok + r_tok > budget:
                parts.append("\n".join([header, sep, *cur]))
                cur, cur_tok = [], head_tok
            cur.append(r)
            cur_tok += r_tok
        if cur:
            parts.append("\n".join([header, sep, *cur]))
        return parts

    def _chunk_website(self, text: str, doc: dict) -> tuple[list[str], list[list[str]]]:
        dept = doc.get("department")
        title = doc.get("title", "Document")
        header = f"[{title}" + (f" | {dept}" if dept else "") + "]\n"
        header_tok = self.tokenizer.count_tokens(header).tokens
        budget = self.max_tokens - header_tok - 20  # slack for the optional "Section:" line

        # expand units, splitting any oversized unit while keeping its heading path
        flat: list[dict[str, Any]] = []
        for u in self._website_units(text):
            tok = self.tokenizer.count_tokens(u["text"]).tokens
            if tok <= budget:
                flat.append(u)
            elif u["table"]:
                for part in self._split_table(u["text"], budget):
                    flat.append({**u, "text": part})
            else:
                for part in self._split_oversized_unit(u["text"]):
                    flat.append({**u, "text": part})

        chunks: list[list[dict[str, Any]]] = []
        cur: list[dict[str, Any]] = []
        cur_tok = header_tok
        for u in flat:
            u_tok = self.tokenizer.count_tokens(u["text"]).tokens
            if cur and cur_tok + u_tok > self.target_tokens:
                chunks.append(cur)
                cur, cur_tok = [], header_tok
            cur.append(u)
            cur_tok += u_tok
        if cur:
            chunks.append(cur)

        # avoid tiny trailing chunks: merge into the previous chunk when it still fits
        def size(units: list[dict[str, Any]]) -> int:
            return header_tok + sum(self.tokenizer.count_tokens(x["text"]).tokens for x in units)

        if len(chunks) > 1 and size(chunks[-1]) < 80 and size(chunks[-2] + chunks[-1]) <= self.max_tokens - 20:
            chunks[-2] = chunks[-2] + chunks[-1]
            chunks.pop()

        out_text: list[str] = []
        out_sections: list[list[str]] = []
        for units in chunks:
            first = units[0]
            first_is_heading = first["text"].lstrip().startswith("#")
            section_line = ""
            if not first_is_heading and first["path"]:
                section_line = f"Section: {first['path']}\n"
            out_text.append(header + section_line + "\n\n".join(u["text"] for u in units))
            paths: list[str] = []
            for u in units:
                if u["path"] and u["path"] not in paths:
                    paths.append(u["path"])
            out_sections.append(paths[:12])
        if not out_text:
            out_text, out_sections = [header.strip()], [[]]
        return out_text, out_sections

    def _chunk_text_blocks(self, text: str) -> list[str]:
        tok = self.tokenizer.count_tokens(text)
        if tok.tokens <= self.max_tokens:
            return [text]

        paragraphs = re.split(r"\n\s*\n", text)
        return self._pack_paragraphs(paragraphs)

    def _split_oversized_unit(self, text: str) -> list[str]:
        """Recursively splits text that exceeds max_tokens down to paragraph, line, sentence, or word chunks."""
        tok_cnt = self.tokenizer.count_tokens(text).tokens
        if tok_cnt <= self.max_tokens:
            return [text]

        # 1. Try double newline first
        parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        if len(parts) > 1:
            out = []
            for p in parts:
                out.extend(self._split_oversized_unit(p))
            return out

        # 2. Try single newline (table rows, lists, spreadsheets)
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        if len(lines) > 1:
            out = []
            cur_lines = []
            cur_tok = 0
            for l in lines:
                l_tok = self.tokenizer.count_tokens(l).tokens
                if cur_tok + l_tok > self.target_tokens and cur_lines:
                    out.append("\n".join(cur_lines))
                    cur_lines = [l]
                    cur_tok = l_tok
                else:
                    cur_lines.append(l)
                    cur_tok += l_tok
            if cur_lines:
                out.append("\n".join(cur_lines))
            return out

        # 3. Try sentences
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip() and s.strip() != text]
        if len(sentences) > 1:
            out = []
            for s in sentences:
                out.extend(self._split_oversized_unit(s))
            return out

        # 4. Word chunks for long continuous text without punctuation
        words = text.split(" ")
        if len(words) > 1:
            out = []
            cur_words = []
            cur_tok = 0
            for w in words:
                w_tok = self.tokenizer.count_tokens(w).tokens
                if cur_tok + w_tok > self.target_tokens and cur_words:
                    out.append(" ".join(cur_words))
                    cur_words = [w]
                    cur_tok = w_tok
                else:
                    cur_words.append(w)
                    cur_tok += w_tok
            if cur_words:
                out.append(" ".join(cur_words))
            return out

        return [text]

    def _pack_paragraphs(self, paras: list[str], header: str = "") -> list[str]:
        """Packs paragraphs into chunks with configurable target size and non-duplicated overlap."""
        header_tokens = self.tokenizer.count_tokens(header).tokens if header else 0
        chunks = []
        current_paras = []
        current_tokens = header_tokens

        # Flatten any oversized units first
        flat_units = []
        for p in paras:
            p_str = p.strip()
            if not p_str:
                continue
            p_tokens = self.tokenizer.count_tokens(p_str).tokens
            if p_tokens + header_tokens > self.max_tokens:
                flat_units.extend(self._split_oversized_unit(p_str))
            else:
                flat_units.append(p_str)

        for unit in flat_units:
            u_tok = self.tokenizer.count_tokens(unit).tokens
            if current_tokens + u_tok > self.target_tokens and current_paras:
                chunks.append(header + "\n\n".join(current_paras))
                # Add overlap from tail
                overlap_paras = []
                o_tok = 0
                for prev_p in reversed(current_paras):
                    p_cnt = self.tokenizer.count_tokens(prev_p).tokens
                    if o_tok + p_cnt <= self.overlap_tokens:
                        overlap_paras.insert(0, prev_p)
                        o_tok += p_cnt
                    else:
                        break
                current_paras = overlap_paras + [unit]
                current_tokens = header_tokens + o_tok + u_tok
            else:
                current_paras.append(unit)
                current_tokens += u_tok

        if current_paras:
            chunks.append(header + "\n\n".join(current_paras))

        return chunks if chunks else [header.strip() if header.strip() else "[Empty Document]"]
