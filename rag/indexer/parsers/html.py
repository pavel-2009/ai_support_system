"""HTML parser for indexer."""

import pathlib
from typing import List, Optional, Tuple
import uuid

from bs4 import BeautifulSoup, Tag

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import RAGParser, normalize_text_for_bge
from rag.schemas.document import RAGBlock, RAGDocument

_NOISE_TAGS = ("script", "style", "nav", "header", "footer", "aside", "noscript")


class HTMLParser(RAGParser):
    """HTML parser extracting main article content split by sections."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse HTML file and return RAGDocument."""
        file_path = pathlib.Path(path)
        raw_html = self._read_text(file_path)

        try:
            soup = BeautifulSoup(raw_html, "html.parser")
        except Exception as exc:
            raise RAGParseError(f"Error parsing HTML file {file_path}: {exc}") from exc

        for tag in soup.find_all(_NOISE_TAGS):
            tag.decompose()

        root = soup.find("article") or soup.find("main") or soup.body or soup
        doc_title = self._extract_title(root, soup)
        extra_title = {"title": doc_title} if doc_title else {}

        document_id = str(uuid.uuid4())
        blocks: List[RAGBlock] = []

        for section_title, body in self._extract_sections(root):
            raw_block = f"# {doc_title}\n\n{body}" if doc_title else body
            text = normalize_text_for_bge(raw_block)
            if not text:
                continue

            blocks.append(
                self._make_block(
                    document_id,
                    file_path,
                    text,
                    block_type="html_section",
                    section=section_title,
                    **extra_title,
                )
            )

        return self._make_document(document_id, file_path, blocks, doc_type="html", **extra_title)

    @staticmethod
    def _extract_title(root: Tag, soup: BeautifulSoup) -> Optional[str]:
        h1 = root.find("h1")
        if h1:
            return normalize_text_for_bge(h1.get_text(" ", strip=True))
        if soup.title:
            return normalize_text_for_bge(soup.title.get_text(" ", strip=True))
        return None

    def _extract_sections(self, root: Tag) -> List[Tuple[str, str]]:
        sections = root.find_all("section", recursive=False) or root.find_all("section")
        if not sections:
            body = self._render_tag_text(root)
            return [("body", body)] if body else []

        result: List[Tuple[str, str]] = []
        for idx, section in enumerate(sections, start=1):
            heading = section.find(["h2", "h3", "h1"])
            title = (
                normalize_text_for_bge(heading.get_text(" ", strip=True))
                if heading
                else str(section.get("id") or f"section_{idx}")
            )
            body = self._render_tag_text(section)
            if body:
                result.append((title, body))
        return result

    @staticmethod
    def _render_tag_text(tag: Tag) -> str:
        """Render block/table/list elements into clean readable text."""
        parts: List[str] = []
        for el in tag.find_all(["h1", "h2", "h3", "h4", "p", "li", "pre", "tr"]):
            if el.name == "tr":
                cells = [c.get_text(" ", strip=True) for c in el.find_all(["th", "td"])]
                if any(cells):
                    parts.append(" | ".join(cells))
            elif el.name == "li":
                parts.append(f"- {el.get_text(' ', strip=True)}")
            elif el.name == "pre":
                parts.append(el.get_text())
            else:
                parts.append(el.get_text(" ", strip=True))

        if not parts:
            return normalize_text_for_bge(tag.get_text("\n", strip=True))
        return normalize_text_for_bge("\n\n".join(parts))
