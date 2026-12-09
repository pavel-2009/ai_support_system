"""JSONL parser for indexer."""

import json
import pathlib
from typing import Any, List
import uuid

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import RAGParser, format_structured_block
from rag.schemas import RAGBlock, RAGDocument


class JSONLParser(RAGParser):
    """JSONL parser creating one RAGBlock per JSON line."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse JSONL file and return RAGDocument."""
        file_path = pathlib.Path(path)

        try:
            raw_text = file_path.read_text(encoding="utf-8")
        except Exception as exc:
            raise RAGParseError(f"Failed to read JSONL file {file_path}: {exc}") from exc

        document_id = str(uuid.uuid4())
        blocks: List[RAGBlock] = []

        for line_number, line in enumerate(raw_text.splitlines(), start=1):
            stripped = line.strip()
            if not stripped:
                continue

            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise RAGParseError(
                    f"Error parsing JSONL file {file_path} at line {line_number}: {exc}"
                ) from exc

            section = self._extract_section_name(obj, f"line_{line_number}")
            blocks.append(
                RAGBlock(
                    id=str(uuid.uuid4()),
                    document_id=document_id,
                    text=format_structured_block(section, obj),
                    metadata={
                        "source": str(file_path),
                        "file_name": file_path.name,
                        "section": section,
                        "line_number": line_number,
                        "type": "jsonl_record",
                    },
                )
            )

        return RAGDocument(
            id=document_id,
            path=file_path,
            blocks=blocks,
            metadata={
                "source": str(file_path),
                "file_name": file_path.name,
                "type": "jsonl",
            },
        )

    def _extract_section_name(self, obj: Any, fallback: str) -> str:
        if isinstance(obj, dict):
            for key in ("id", "title", "name", "error_code", "schema_id"):
                value = obj.get(key)
                if value:
                    return str(value)
        return fallback
