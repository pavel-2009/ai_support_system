"""TOML parser for indexer."""

import pathlib
import tomllib
from typing import Any, Dict, List
import uuid

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import RAGParser, format_structured_block
from rag.schemas import RAGBlock, RAGDocument


class TOMLParser(RAGParser):
    """TOML parser."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse TOML file and return RAGDocument."""
        file_path = pathlib.Path(path)

        try:
            with open(file_path, "rb") as f:
                data = tomllib.load(f)
        except Exception as exc:
            raise RAGParseError(f"Failed to parse TOML file: {exc}") from exc

        document_id = str(uuid.uuid4())
        blocks: List[RAGBlock] = []
        root_scalars: Dict[str, Any] = {}

        for key, value in data.items():
            if not isinstance(value, dict):
                root_scalars[key] = value
                continue

            block = RAGBlock(
                id=str(uuid.uuid4()),
                document_id=document_id,
                text=self._format_section(key, value),
                metadata={
                    "source": str(file_path),
                    "file_name": file_path.name,
                    "section": key,
                    "type": "toml_section",
                },
            )
            blocks.append(block)

        if root_scalars:
            blocks.insert(
                0,
                RAGBlock(
                    id=str(uuid.uuid4()),
                    document_id=document_id,
                    text=self._format_section("root", root_scalars),
                    metadata={
                        "source": str(file_path),
                        "file_name": file_path.name,
                        "section": "root",
                        "type": "toml_root",
                    },
                ),
            )

        return RAGDocument(
            id=document_id,
            path=file_path,
            blocks=blocks,
            metadata={
                "source": str(file_path),
                "file_name": file_path.name,
                "type": "toml",
            },
        )

    def _format_section(self, section_name: str, data: dict[str, Any]) -> str:
        """Format TOML dictionary into clean structured text for BGE embeddings."""
        return format_structured_block(section_name, data)
