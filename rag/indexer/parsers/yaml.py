"""YAML parser for indexer."""

import pathlib
from typing import List
import uuid
import yaml

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import (
    RAGParser,
    extract_block_title,
    format_structured_block,
    humanize_identifier,
)
from rag.schemas.document import RAGBlock, RAGDocument


class YAMLParser(RAGParser):
    """YAML parser."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse YAML file and return RAGDocument."""
        file_path = pathlib.Path(path)

        try:
            data = yaml.safe_load(self._read_text(file_path)) or {}
        except RAGParseError:
            raise
        except yaml.YAMLError as exc:
            raise RAGParseError(f"Error parsing YAML file {file_path}: {exc}") from exc

        if not isinstance(data, dict):
            raise RAGParseError(f"YAML root must be a mapping in {file_path}")

        document_id = str(uuid.uuid4())
        doc_title = humanize_identifier(file_path.stem)
        blocks: List[RAGBlock] = [
            self._make_block(
                document_id,
                file_path,
                format_structured_block(str(key), value),
                block_type="yaml_section",
                section=str(key),
                title=extract_block_title(value, doc_title, str(key)),
            )
            for key, value in data.items()
        ]

        return self._make_document(document_id, file_path, blocks, doc_type="yaml", title=doc_title)
