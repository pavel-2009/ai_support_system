"""Base parser class and shared BGE-oriented text formatting helpers."""

from abc import ABC, abstractmethod
import pathlib
import re
from typing import Any, List
import uuid

from rag.exceptions import RAGParseError
from rag.schemas.document import RAGBlock, RAGDocument

_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_SECTION_NAME_KEYS = ("error_code", "schema_id", "id", "title", "name")


def normalize_text_for_bge(text: str) -> str:
    """Normalize whitespace and line endings for clean BGE embeddings."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = "\n".join(line.rstrip() for line in normalized.split("\n"))
    return _MULTI_NEWLINE_RE.sub("\n\n", cleaned).strip()


def _format_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, str):
        return normalize_text_for_bge(value)
    return str(value)


def _is_scalar(value: Any) -> bool:
    return not isinstance(value, (dict, list, tuple, set))


def format_structured_lines(data: Any, indent: int = 0) -> List[str]:
    """Format nested dicts/lists/scalars into clean key-value lines for BGE."""
    prefix = "  " * indent
    lines: List[str] = []

    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, dict):
                lines.append(f"{prefix}{key}:" if value else f"{prefix}{key}: {{}}")
                if value:
                    lines.extend(format_structured_lines(value, indent + 1))
            elif isinstance(value, (list, tuple)):
                items = list(value)
                if not items:
                    lines.append(f"{prefix}{key}: []")
                elif all(_is_scalar(item) for item in items):
                    rendered = [_format_scalar(item) for item in items]
                    inline = ", ".join(rendered)
                    if all("\n" not in s and len(s) <= 40 for s in rendered) and len(inline) <= 80:
                        lines.append(f"{prefix}{key}: {inline}")
                    else:
                        lines.append(f"{prefix}{key}:")
                        lines.extend(format_structured_lines(items, indent + 1))
                else:
                    lines.append(f"{prefix}{key}:")
                    lines.extend(format_structured_lines(items, indent + 1))
            else:
                scalar_str = _format_scalar(value)
                if "\n" in scalar_str:
                    lines.append(f"{prefix}{key}:")
                    lines.extend(f"{prefix}  {sub}" if sub else "" for sub in scalar_str.split("\n"))
                else:
                    lines.append(f"{prefix}{key}: {scalar_str}")
        return lines

    if isinstance(data, (list, tuple)):
        for item in data:
            if _is_scalar(item):
                scalar_str = _format_scalar(item)
                if "\n" in scalar_str:
                    first, *rest = scalar_str.split("\n")
                    lines.append(f"{prefix}- {first}")
                    lines.extend(f"{prefix}  {sub}" if sub else "" for sub in rest)
                else:
                    lines.append(f"{prefix}- {scalar_str}")
            elif isinstance(item, dict) and item:
                dict_lines = format_structured_lines(item, indent + 1)
                lines.append(f"{prefix}- {dict_lines[0].lstrip()}")
                lines.extend(dict_lines[1:])
            else:
                lines.append(f"{prefix}-")
                lines.extend(format_structured_lines(item, indent + 1))
        return lines

    lines.append(f"{prefix}{_format_scalar(data)}")
    return lines


def format_structured_block(title: str | None, data: Any) -> str:
    """Format a structured block with an optional section header for BGE."""
    body = "\n".join(format_structured_lines(data))
    if title:
        return normalize_text_for_bge(f"[{title}]\n{body}" if body else f"[{title}]")
    return normalize_text_for_bge(body)


def humanize_identifier(name: str) -> str:
    """Convert snake_case or kebab-case identifier into a readable title."""
    cleaned = re.sub(r"[_-]+", " ", name).strip()
    if not cleaned:
        return name
    return cleaned[0].upper() + cleaned[1:]


def extract_section_name(obj: Any, fallback: str) -> str:
    """Extract a human-readable section name from a mapping, or return fallback."""
    if isinstance(obj, dict):
        for key in _SECTION_NAME_KEYS:
            value = obj.get(key)
            if value:
                return str(value)
    return fallback


def extract_block_title(obj: Any, doc_title: str, fallback_section: str) -> str:
    """Extract a descriptive title for a structured block, falling back to doc_title + section."""
    if isinstance(obj, dict):
        for key in ("title", "name", "plan_name"):
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                text = normalize_text_for_bge(value)
                return text if key == "title" else f"{doc_title}: {text}"
        error_code = obj.get("error_code")
        if error_code:
            http_status = obj.get("http_status")
            label = f"{error_code} (HTTP {http_status})" if http_status else str(error_code)
            return f"{doc_title}: {label}"
        schema_id = obj.get("schema_id")
        if schema_id:
            return f"{doc_title}: {schema_id}"
    return f"{doc_title}: {humanize_identifier(fallback_section)}"


class RAGParser(ABC):
    """Base parser interface for RAG documents."""

    @abstractmethod
    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse a file into a RAGDocument."""

    @staticmethod
    def _read_text(file_path: pathlib.Path) -> str:
        try:
            return file_path.read_text(encoding="utf-8")
        except Exception as exc:
            raise RAGParseError(f"Failed to read file {file_path}: {exc}") from exc

    @staticmethod
    def _make_block(
        document_id: str,
        file_path: pathlib.Path,
        text: str,
        block_type: str,
        section: str,
        **extra_metadata: Any,
    ) -> RAGBlock:
        metadata: dict[str, Any] = {
            "source": str(file_path),
            "file_name": file_path.name,
            "section": section,
            "type": block_type,
            **extra_metadata,
        }
        return RAGBlock(
            id=str(uuid.uuid4()),
            document_id=document_id,
            text=text,
            metadata=metadata,
        )

    @staticmethod
    def _make_document(
        document_id: str,
        file_path: pathlib.Path,
        blocks: List[RAGBlock],
        doc_type: str,
        **extra_metadata: Any,
    ) -> RAGDocument:
        metadata: dict[str, Any] = {
            "source": str(file_path),
            "file_name": file_path.name,
            "type": doc_type,
            **extra_metadata,
        }
        return RAGDocument(
            id=document_id,
            path=file_path,
            blocks=blocks,
            metadata=metadata,
        )
