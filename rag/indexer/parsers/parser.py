"""Parsing entrypoint for RAG."""

from collections.abc import Iterable, Mapping
import pathlib
from typing import List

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

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(PARSERS.keys())


class DocumentParser:
    """Facade for parsing RAG files into RAGDocument objects."""

    def __init__(self, parsers: Mapping[str, RAGParser] | None = None) -> None:
        self._parsers = {ext.lower(): parser for ext, parser in (parsers or PARSERS).items()}

    def parse_file(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse a single file using the parser matching its extension."""
        file_path = pathlib.Path(path)
        parser = self._parsers.get(file_path.suffix.lower())
        if parser is None:
            raise RAGParseError(f"Unsupported file extension: {file_path.suffix or '<none>'}")
        return parser.parse(file_path)

    def parse_files(self, paths: Iterable[pathlib.Path | str]) -> List[RAGDocument]:
        """Parse multiple files into RAGDocument objects."""
        return [self.parse_file(file_path) for file_path in paths]


_DEFAULT_DOCUMENT_PARSER = DocumentParser()


def parse_file(path: pathlib.Path | str) -> RAGDocument:
    """Parse a single file using the default parser registry."""
    return _DEFAULT_DOCUMENT_PARSER.parse_file(path)


def parse_files(paths: Iterable[pathlib.Path | str]) -> List[RAGDocument]:
    """Parse multiple files using the default parser registry."""
    return _DEFAULT_DOCUMENT_PARSER.parse_files(paths)
