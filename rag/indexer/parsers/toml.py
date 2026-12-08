"""TOML parser for indexer"""

import tomllib
import pathlib
import uuid
from typing import List, Dict, Any

from rag.indexer.parsers.base import RAGParser
from rag.indexer.schemas import RAGDocument, RAGBlock
from rag.exceptions import RAGParseError


class TOMLParser(RAGParser):
    """TOML parser"""

    def parse(self, path: pathlib.Path) -> RAGDocument:
        """Parse TOML file and return RAGDocument"""
        
        try:
            with open(path, "rb") as f:
                data = tomllib.load(f)
        except Exception as e:
            raise RAGParseError(f"Failed to parse TOML file: {e}")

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
                    "source": str(path),
                    "file_name": path.name,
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
                        "source": str(path),
                        "file_name": path.name,
                        "section": "root",
                        "type": "toml_root",
                    },
                ),
            )

        return RAGDocument(
            id=document_id,
            path=path,
            blocks=blocks,
            metadata={
                "source": str(path),
                "file_name": path.name,
                "type": "toml",
            },
        )

    def _format_section(self, section_name: str, data: dict[str, Any], indent: int = 0) -> str:
        """Format TOML dictionary into readable structured text for embeddings"""

        lines = [f"[{section_name}]"] if indent == 0 else []
        prefix = "  " * indent

        for k, v in data.items():
            if isinstance(v, dict):
                lines.append(f"{prefix}[{section_name}.{k}]")
                lines.append(self._format_section(f"{section_name}.{k}", v, indent + 1))
            elif isinstance(v, list):
                items_str = ", ".join(str(item) for item in v)
                lines.append(f"{prefix}{k}: [{items_str}]")
            else:
                lines.append(f"{prefix}{k}: {v}")

        return "\n".join(lines)
