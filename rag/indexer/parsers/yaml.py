"""YAML parser for indexer."""

import pathlib
from typing import Any, List
import uuid
import yaml

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import RAGParser, format_structured_block
from rag.schemas import RAGBlock, RAGDocument


class YAMLParser(RAGParser):
    """YAML parser."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse YAML file and return RAGDocument."""
        file_path = pathlib.Path(path)

        try:
            with open(file_path, encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except yaml.YAMLError as exc:
            raise RAGParseError(f"Error parsing YAML file {file_path}: {exc}") from exc
        except Exception as exc:
            raise RAGParseError(f"Unexpected error parsing YAML file {file_path}: {exc}") from exc

        if data is None:
            data = {}
        elif not isinstance(data, dict):
            raise RAGParseError(f"YAML root must be a mapping in {file_path}")

        document_id = str(uuid.uuid4())
        blocks: List[RAGBlock] = []

        for key, value in data.items():
            section = str(key)
            block = RAGBlock(
                id=str(uuid.uuid4()),
                document_id=document_id,
                text=self._format_text(section, value),
                metadata={
                    "source": str(file_path),
                    "file_name": file_path.name,
                    "section": section,
                    "type": "yaml_section",
                },
            )
            blocks.append(block)

        return RAGDocument(
            id=document_id,
            path=file_path,
            blocks=blocks,
            metadata={
                "source": str(file_path),
                "file_name": file_path.name,
                "type": "yaml",
            },
        )

    def _format_text(self, key: str, value: Any) -> str:
        """Format YAML section into clean BGE-friendly text."""
        return format_structured_block(key, value)
