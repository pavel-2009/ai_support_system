"""JSON parser for indexer."""

import json
import pathlib
from typing import Any, List
import uuid

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import RAGParser, format_structured_block
from rag.schemas import RAGBlock, RAGDocument


class JSONParser(RAGParser):
    """JSON parser splitting documents by `entries` items."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse JSON file and return RAGDocument."""
        file_path = pathlib.Path(path)

        try:
            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as exc:
            raise RAGParseError(f"Error parsing JSON file {file_path}: {exc}") from exc
        except Exception as exc:
            raise RAGParseError(f"Unexpected error parsing JSON file {file_path}: {exc}") from exc

        document_id = str(uuid.uuid4())
        blocks: List[RAGBlock] = []
        doc_metadata: dict[str, Any] = {
            "source": str(file_path),
            "file_name": file_path.name,
            "type": "json",
        }

        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            if isinstance(data.get("catalog_metadata"), dict):
                doc_metadata["catalog_metadata"] = data["catalog_metadata"]

            for idx, entry in enumerate(data["entries"]):
                section = self._extract_section_name(entry, f"entry_{idx}")
                blocks.append(
                    RAGBlock(
                        id=str(uuid.uuid4()),
                        document_id=document_id,
                        text=format_structured_block(section, entry),
                        metadata={
                            "source": str(file_path),
                            "file_name": file_path.name,
                            "section": section,
                            "entry_index": idx,
                            "type": "json_entry",
                        },
                    )
                )
        elif isinstance(data, list):
            for idx, entry in enumerate(data):
                section = self._extract_section_name(entry, f"entry_{idx}")
                blocks.append(
                    RAGBlock(
                        id=str(uuid.uuid4()),
                        document_id=document_id,
                        text=format_structured_block(section, entry),
                        metadata={
                            "source": str(file_path),
                            "file_name": file_path.name,
                            "section": section,
                            "entry_index": idx,
                            "type": "json_entry",
                        },
                    )
                )
        elif isinstance(data, dict):
            for key, value in data.items():
                section = str(key)
                blocks.append(
                    RAGBlock(
                        id=str(uuid.uuid4()),
                        document_id=document_id,
                        text=format_structured_block(section, value),
                        metadata={
                            "source": str(file_path),
                            "file_name": file_path.name,
                            "section": section,
                            "type": "json_section",
                        },
                    )
                )
        else:
            raise RAGParseError(f"Unsupported JSON root type in {file_path}: {type(data).__name__}")

        return RAGDocument(
            id=document_id,
            path=file_path,
            blocks=blocks,
            metadata=doc_metadata,
        )

    def _extract_section_name(self, entry: Any, fallback: str) -> str:
        if isinstance(entry, dict):
            for key in ("error_code", "schema_id", "id", "title", "name"):
                value = entry.get(key)
                if value:
                    return str(value)
        return fallback
