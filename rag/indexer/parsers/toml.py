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
                text=self._format_data(data),
                metadata={
                    "source": str(path),
                    "file_name": path.name,
                    "section": key,
                    "type": "toml_section",
                },
            )
