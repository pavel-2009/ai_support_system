"""Base parser class and shared BGE-oriented text formatting helpers."""

import pathlib
import re
from typing import Any, List

from rag.schemas import RAGDocument

_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def normalize_text_for_bge(text: str) -> str:
    """Normalize whitespace and line endings for clean BGE embeddings."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    cleaned = "\n".join(lines)
    cleaned = _MULTI_NEWLINE_RE.sub("\n\n", cleaned)
    return cleaned.strip()


def _is_scalar(value: Any) -> bool:
    return not isinstance(value, (dict, list, tuple, set))


def _format_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, str):
        return normalize_text_for_bge(value)
    return str(value)


def format_structured_lines(data: Any, indent: int = 0) -> List[str]:
    """Format nested dicts/lists/scalars into clean key-value lines for BGE."""
    prefix = "  " * indent
    lines: List[str] = []

    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, dict):
                if not value:
                    lines.append(f"{prefix}{key}: {{}}")
                else:
                    lines.append(f"{prefix}{key}:")
                    lines.extend(format_structured_lines(value, indent + 1))
            elif isinstance(value, (list, tuple)):
                lines.extend(_format_keyed_list(str(key), list(value), indent))
            else:
                scalar_str = _format_scalar(value)
                if "\n" in scalar_str:
                    lines.append(f"{prefix}{key}:")
                    for subline in scalar_str.split("\n"):
                        lines.append(f"{prefix}  {subline}" if subline else "")
                else:
                    lines.append(f"{prefix}{key}: {scalar_str}")
        return lines

    if isinstance(data, (list, tuple)):
        for item in data:
            if _is_scalar(item):
                lines.append(f"{prefix}- {_format_scalar(item)}")
            else:
                lines.append(f"{prefix}-")
                lines.extend(format_structured_lines(item, indent + 1))
        return lines

    lines.append(f"{prefix}{_format_scalar(data)}")
    return lines


def _format_keyed_list(key: str, items: List[Any], indent: int) -> List[str]:
    prefix = "  " * indent
    if not items:
        return [f"{prefix}{key}: []"]

    if all(_is_scalar(item) for item in items):
        rendered = [_format_scalar(item) for item in items]
        inline = ", ".join(rendered)
        if (
            all("\n" not in s and len(s) <= 40 for s in rendered)
            and len(inline) <= 80
        ):
            return [f"{prefix}{key}: {inline}"]

    lines = [f"{prefix}{key}:"]
    child_prefix = "  " * (indent + 1)
    for item in items:
        if _is_scalar(item):
            scalar_str = _format_scalar(item)
            if "\n" in scalar_str:
                first, *rest = scalar_str.split("\n")
                lines.append(f"{child_prefix}- {first}")
                for subline in rest:
                    lines.append(f"{child_prefix}  {subline}" if subline else "")
            else:
                lines.append(f"{child_prefix}- {scalar_str}")
        elif isinstance(item, dict) and item:
            dict_lines = format_structured_lines(item, indent + 2)
            if dict_lines:
                first_line = dict_lines[0].lstrip()
                lines.append(f"{child_prefix}- {first_line}")
                lines.extend(dict_lines[1:])
        else:
            lines.append(f"{child_prefix}-")
            lines.extend(format_structured_lines(item, indent + 2))
    return lines


def format_structured_block(title: str | None, data: Any) -> str:
    """Format a structured block with an optional section header for BGE."""
    body_lines = format_structured_lines(data)
    if title:
        body = "\n".join(body_lines)
        return normalize_text_for_bge(f"[{title}]\n{body}" if body else f"[{title}]")
    return normalize_text_for_bge("\n".join(body_lines))


class RAGParser:
    """Base parser interface for RAG documents."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        raise NotImplementedError
