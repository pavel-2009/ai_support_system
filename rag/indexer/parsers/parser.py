"""Parsing entrypoint for RAG."""

import pathlib
from typing import List

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings
from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import RAGParser
from rag.indexer.parsers.csv import CSVParser
from rag.indexer.parsers.html import HTMLParser
from rag.indexer.parsers.json import JSONParser
from rag.indexer.parsers.jsonl import JSONLParser
from rag.indexer.parsers.md import MDParser
from rag.indexer.parsers.toml import TOMLParser
from rag.indexer.parsers.txt import TXTParser
from rag.indexer.parsers.yaml import YAMLParser
from rag.schemas import RAGDocument

_YAML_PARSER = YAMLParser()
_HTML_PARSER = HTMLParser()

PARSERS: dict[str, RAGParser] = {
    ".yaml": _YAML_PARSER,
    ".yml": _YAML_PARSER,
    ".csv": CSVParser(),
    ".html": _HTML_PARSER,
    ".htm": _HTML_PARSER,
    ".json": JSONParser(),
    ".jsonl": JSONLParser(),
    ".md": MDParser(),
    ".txt": TXTParser(),
    ".toml": TOMLParser(),
}


def parse_file(path: pathlib.Path | str) -> RAGDocument:
    """Parse a single file using the parser matching its extension."""
    file_path = pathlib.Path(path)
    parser = PARSERS.get(file_path.suffix.lower())
    if parser is None:
        raise RAGParseError(f"Unsupported file extension: {file_path.suffix or '<none>'}")
    return parser.parse(file_path)


class Parser:
    """RAG directory parser."""

    def __init__(self, path: pathlib.Path | str = settings.RAG_DATA_PATH):
        self.path = pathlib.Path(path)

    def discover_files(self) -> List[pathlib.Path]:
        """Collect supported files in self.path, skipping evaluation directories."""
        if not self.path.exists():
            raise RAGParseError(f"Directory not found: {self.path}")
        if not self.path.is_dir():
            raise RAGParseError(f"Path is not a directory: {self.path}")

        files = [
            file_path
            for file_path in self.path.rglob("*")
            if file_path.is_file()
            and file_path.suffix.lower() in PARSERS
            and not any(part.startswith(("_eval", "eval_")) for part in file_path.relative_to(self.path).parts)
        ]
        return sorted(files)

    def parse(self) -> List[RAGDocument]:
        """Parse all supported files in self.path into RAGDocument objects."""
        return [parse_file(file_path) for file_path in self.discover_files()]
