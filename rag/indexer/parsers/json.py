"""JSON parser for indexer."""

import json
import pathlib
from typing import Any, List
import uuid

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import RAGParser, extract_section_name, format_structured_block
from rag.schemas.document import RAGBlock, RAGDocument


class JSONParser(RAGParser):
    """JSON parser splitting documents by entries or top-level keys."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse JSON file and return RAGDocument."""
        file_path = pathlib.Path(path)

        try:
            data = json.loads(self._read_text(file_path))
        except RAGParseError:
            raise
        except json.JSONDecodeError as exc:
            raise RAGParseError(f"Error parsing JSON file {file_path}: {exc}") from exc

        document_id = str(uuid.uuid4())
        blocks: List[RAGBlock] = []
        extra_doc_meta: dict[str, Any] = {}

        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            if isinstance(data.get("catalog_metadata"), dict):
                extra_doc_meta["catalog_metadata"] = data["catalog_metadata"]
            entries = data["entries"]
        elif isinstance(data, list):
            entries = data
        elif isinstance(data, dict):
            entries = None
            for key, value in data.items():
                section = str(key)
                blocks.append(
                    self._make_block(
                        document_id,
                        file_path,
                        format_structured_block(section, value),
                        block_type="json_section",
                        section=section,
                    )
                )
        else:
            raise RAGParseError(f"Unsupported JSON root type in {file_path}: {type(data).__name__}")

        if entries is not None:
            for idx, entry in enumerate(entries):
                section = extract_section_name(entry, f"entry_{idx}")
                blocks.append(
                    self._make_block(
                        document_id,
                        file_path,
                        format_structured_block(section, entry),
                        block_type="json_entry",
                        section=section,
                        entry_index=idx,
                    )
                )

        return self._make_document(document_id, file_path, blocks, doc_type="json", **extra_doc_meta)
