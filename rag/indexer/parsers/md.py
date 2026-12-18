"""Markdown parser for indexer using markdown-it-py."""

import pathlib
from typing import List, Optional, Tuple
import uuid

from markdown_it import MarkdownIt

from rag.indexer.parsers.base import RAGParser, normalize_text_for_bge
from rag.schemas.document import RAGBlock, RAGDocument

_MD = MarkdownIt()


class MDParser(RAGParser):
    """Markdown parser splitting documents by top-level headings."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse Markdown file and return RAGDocument."""
        file_path = pathlib.Path(path)
        raw_text = self._read_text(file_path)

        document_id = str(uuid.uuid4())
        doc_title, sections = self._split_sections(raw_text)
        extra_title = {"title": doc_title} if doc_title else {}

        blocks: List[RAGBlock] = []
        for section_title, section_body in sections:
            raw_block = (
                f"# {doc_title}\n\n{section_body}"
                if doc_title and section_title != doc_title
                else section_body
            )
            full_text = normalize_text_for_bge(raw_block)
            if not full_text:
                continue

            blocks.append(
                self._make_block(
                    document_id,
                    file_path,
                    full_text,
                    block_type="md_section",
                    section=section_title,
                    **extra_title,
                )
            )

        return self._make_document(document_id, file_path, blocks, doc_type="md", **extra_title)

    def _split_sections(
        self, raw_text: str
    ) -> Tuple[Optional[str], List[Tuple[str, str]]]:
        """Split Markdown into sections using markdown-it-py heading tokens."""
        normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
        lines = normalized.split("\n")
        tokens = _MD.parse(normalized)

        headings: List[Tuple[int, int, str]] = [
            (token.map[0], int(token.tag[1:]), tokens[idx + 1].content.strip())
            for idx, token in enumerate(tokens)
            if token.type == "heading_open" and token.map
        ]

        if not headings:
            body = normalize_text_for_bge(normalized)
            return None, [("body", body)] if body else []

        h1_headings = [h for h in headings if h[1] == 1]
        h2_headings = [h for h in headings if h[1] == 2]

        doc_title: Optional[str] = h1_headings[0][2] if len(h1_headings) == 1 else None

        if doc_title and h2_headings:
            split_points = h2_headings
            intro_start = h1_headings[0][0] + 1
        else:
            min_level = min(level for _, level, _ in headings)
            split_points = [h for h in headings if h[1] == min_level]
            intro_start = 0

        sections: List[Tuple[str, str]] = []
        intro_body = normalize_text_for_bge("\n".join(lines[intro_start : split_points[0][0]]))
        if intro_body:
            sections.append((doc_title or "intro", intro_body))

        for pos, (line_idx, _level, title) in enumerate(split_points):
            next_idx = split_points[pos + 1][0] if pos + 1 < len(split_points) else len(lines)
            chunk_text = normalize_text_for_bge("\n".join(lines[line_idx:next_idx]))
            if chunk_text:
                sections.append((title, chunk_text))

        return doc_title, sections
