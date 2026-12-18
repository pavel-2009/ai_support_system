"""TXT parser for indexer."""

import pathlib
import re
from typing import List, Optional, Tuple
import uuid

from rag.indexer.parsers.base import RAGParser, normalize_text_for_bge
from rag.schemas.document import RAGBlock, RAGDocument

_TXT_HEADER_RE = re.compile(r"^(\d+\.\s*\S.*)$")


class TXTParser(RAGParser):
    """TXT parser splitting documents by numbered section headers (e.g. `1. TITLE`)."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse TXT file and return RAGDocument."""
        file_path = pathlib.Path(path)
        raw_text = self._read_text(file_path)

        document_id = str(uuid.uuid4())
        doc_title, sections = self._split_sections(raw_text)
        extra_title = {"title": doc_title} if doc_title else {}

        blocks: List[RAGBlock] = []
        for section_title, body in sections:
            text = normalize_text_for_bge("\n\n".join(p for p in (doc_title, section_title, body) if p))
            if not text:
                continue

            blocks.append(
                self._make_block(
                    document_id,
                    file_path,
                    text,
                    block_type="txt_section",
                    section=section_title or doc_title or "body",
                    **extra_title,
                )
            )

        return self._make_document(document_id, file_path, blocks, doc_type="txt", **extra_title)

    def _split_sections(
        self, raw_text: str
    ) -> Tuple[Optional[str], List[Tuple[Optional[str], str]]]:
        """Split raw TXT content into optional document title and numbered sections."""
        lines = raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

        preamble_lines: List[str] = []
        sections: List[Tuple[str, List[str]]] = []
        current_header: Optional[str] = None
        current_lines: List[str] = []

        for line in lines:
            match = _TXT_HEADER_RE.match(line.strip())
            if match:
                if current_header is not None:
                    sections.append((current_header, current_lines))
                current_header = match.group(1)
                current_lines = []
            elif current_header is None:
                preamble_lines.append(line)
            else:
                current_lines.append(line)

        if current_header is not None:
            sections.append((current_header, current_lines))

        preamble = normalize_text_for_bge("\n".join(preamble_lines))
        if not sections:
            return None, [(None, preamble)] if preamble else []

        preamble_paragraphs = [p for p in preamble.split("\n\n") if p.strip()] if preamble else []
        doc_title = preamble_paragraphs[0] if preamble_paragraphs else None

        result: List[Tuple[Optional[str], str]] = []
        if len(preamble_paragraphs) > 1:
            result.append(("intro", "\n\n".join(preamble_paragraphs[1:])))

        for header, body_lines in sections:
            result.append((header, normalize_text_for_bge("\n".join(body_lines))))

        return doc_title, result
