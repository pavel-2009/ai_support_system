"""TOML parser for indexer"""

import tomllib
import pathlib

from rag.indexer.parsers.base import RAGParser
from rag.indexer.schemas import RAGDocument, RAGBlock


class TOMLParser(RAGParser):
    """TOML parser"""

    def parse(self, path: pathlib.Path) -> RAGDocument:
        """Parse TOML file and return RAGDocument"""
        try:
            with open(path, "rb") as f:
                data = tomllib.load(f)
        except Exception as e:
            raise RAGError(f"Failed to parse TOML file: {e}")

        
