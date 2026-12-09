"""TXT parser for indexer."""

import pathlib
import re
from typing import List, Optional, Tuple
import uuid

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import RAGParser, normalize_text_for_bge
from rag.schemas import RAGBlock, RAGDocument

_TXT_HEADER_RE = re.compile(r"^(\d+\.\s*\S.*)$")


class TXTParser(RAGParser):
    """TXT parser splitting documents by numbered section headers (e.g. `1.TITLE`)."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse TXT file and return RAGDocument."""
        file_path = pathlib.Path(path)

        try:
            raw_text = file_path.read_text(encoding="utf-8")
        except Exception as exc:
            raise RAGParseError(f"Failed to read TXT file {file_path}: {exc}") from exc

        document_id = str(uuid.uuid4())
        doc_title, sections = self._split_sections(raw_text)
        blocks: List[RAGBlock] = []

        for section_title, body in sections:
            parts = [part for part in (doc_title, section_title, body) if part]
            text = normalize_text_for_bge("\n\n".join(parts))
            if not text:
                continue

            metadata = {
                "source": str(file_path),
                "file_name": file_path.name,
                "section": section_title or doc_title or "body",
                "type": "txt_section",
            }
            if doc_title:
                metadata["title"] = doc_title

            blocks.append(
                RAGBlock(
                    id=str(uuid.uuid4()),
                    document_id=document_id,
                    text=text,
                    metadata=metadata,
                )
            )

        doc_metadata = {
            "source": str(file_path),
            "file_name": file_path.name,
            "type": "txt",
        }
        if doc_title:
            doc_metadata["title"] = doc_title

        return RAGDocument(
            id=document_id,
            path=file_path,
            blocks=blocks,
            metadata=doc_metadata,
        )

    def _split_sections(
        self, raw_text: str
    ) -> Tuple[Optional[str], List[Tuple[Optional[str], str]]]:
        """Split raw TXT content into optional document title and numbered sections."""
        normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
        lines = normalized.split("\n")

        preamble_lines: List[str] = []
        sections: List[Tuple[Optional[str], List[str]]] = []
        current_header: Optional[str] = None
        current_lines: List[str] = []

        for line in lines:
            stripped = line.strip()
            match = _TXT_HEADER_RE.match(stripped)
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
        doc_title: Optional[str] = None
        result: List[Tuple[Optional[str], str]] = []

        if preamble_paragraphs:
            doc_title = preamble_paragraphs[0]
            if len(preamble_paragraphs) > 1:
                result.append(("intro", "\n\n".join(preamble_paragraphs[1:])))

        for header, body_lines in sections:
            result.append((header, normalize_text_for_bge("\n".join(body_lines))))

        return doc_title, result
