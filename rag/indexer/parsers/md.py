"""Markdown parser for indexer."""

import pathlib
import re
from typing import List, Optional, Tuple
import uuid

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import RAGParser, normalize_text_for_bge
from rag.schemas import RAGBlock, RAGDocument

_ATX_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")


class MDParser(RAGParser):
    """Markdown parser splitting documents by top-level headings."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse Markdown file and return RAGDocument."""
        file_path = pathlib.Path(path)

        try:
            raw_text = file_path.read_text(encoding="utf-8")
        except Exception as exc:
            raise RAGParseError(f"Failed to read Markdown file {file_path}: {exc}") from exc

        document_id = str(uuid.uuid4())
        doc_title, sections = self._split_sections(raw_text)
        blocks: List[RAGBlock] = []

        for section_title, section_body in sections:
            if doc_title and section_title != doc_title:
                full_text = normalize_text_for_bge(f"# {doc_title}\n\n{section_body}")
            else:
                full_text = normalize_text_for_bge(section_body)

            if not full_text:
                continue

            metadata = {
                "source": str(file_path),
                "file_name": file_path.name,
                "section": section_title,
                "type": "md_section",
            }
            if doc_title:
                metadata["title"] = doc_title

            blocks.append(
                RAGBlock(
                    id=str(uuid.uuid4()),
                    document_id=document_id,
                    text=full_text,
                    metadata=metadata,
                )
            )

        doc_metadata = {
            "source": str(file_path),
            "file_name": file_path.name,
            "type": "md",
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
    ) -> Tuple[Optional[str], List[Tuple[str, str]]]:
        """Split Markdown into sections by top-level headings outside fenced code blocks."""
        normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
        lines = normalized.split("\n")

        headings: List[Tuple[int, int, str]] = []
        in_fence = False
        fence_marker = ""

        for idx, line in enumerate(lines):
            fence_match = _FENCE_RE.match(line)
            if fence_match:
                marker = fence_match.group(1)
                if not in_fence:
                    in_fence = True
                    fence_marker = marker
                elif marker == fence_marker:
                    in_fence = False
                    fence_marker = ""
                continue

            if in_fence:
                continue

            heading_match = _ATX_HEADING_RE.match(line)
            if heading_match:
                level = len(heading_match.group(1))
                title = heading_match.group(2).strip()
                headings.append((idx, level, title))

        h1_headings = [h for h in headings if h[1] == 1]
        h2_headings = [h for h in headings if h[1] == 2]

        doc_title: Optional[str] = h1_headings[0][2] if len(h1_headings) == 1 else None

        if len(h1_headings) == 1 and h2_headings:
            split_points = h2_headings
            h1_line_idx = h1_headings[0][0]
            first_h2_idx = h2_headings[0][0]
            intro_body = normalize_text_for_bge("\n".join(lines[h1_line_idx + 1 : first_h2_idx]))
        elif h1_headings:
            split_points = h1_headings
            intro_body = ""
        elif headings:
            min_level = min(h[1] for h in headings)
            split_points = [h for h in headings if h[1] == min_level]
            intro_body = normalize_text_for_bge("\n".join(lines[: split_points[0][0]]))
        else:
            body = normalize_text_for_bge(normalized)
            return None, [("body", body)] if body else []

        sections: List[Tuple[str, str]] = []
        if intro_body:
            sections.append((doc_title or "intro", intro_body))

        for pos, (line_idx, _level, title) in enumerate(split_points):
            next_idx = split_points[pos + 1][0] if pos + 1 < len(split_points) else len(lines)
            chunk_text = normalize_text_for_bge("\n".join(lines[line_idx:next_idx]))
            if chunk_text:
                sections.append((title, chunk_text))

        return doc_title, sections
