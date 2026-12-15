"""RAG document parsers."""

from rag.indexer.parsers.base import RAGParser
from rag.indexer.parsers.csv import CSVParser
from rag.indexer.parsers.html import HTMLParser
from rag.indexer.parsers.json import JSONParser
from rag.indexer.parsers.jsonl import JSONLParser
from rag.indexer.parsers.md import MDParser
from rag.indexer.parsers.parser import (
    PARSERS,
    SUPPORTED_EXTENSIONS,
    DocumentParser,
    parse_file,
    parse_files,
)
from rag.indexer.parsers.toml import TOMLParser
from rag.indexer.parsers.txt import TXTParser
from rag.indexer.parsers.yaml import YAMLParser

__all__ = [
    "RAGParser",
    "YAMLParser",
    "TOMLParser",
    "TXTParser",
    "MDParser",
    "HTMLParser",
    "CSVParser",
    "JSONParser",
    "JSONLParser",
    "PARSERS",
    "SUPPORTED_EXTENSIONS",
    "DocumentParser",
    "parse_file",
    "parse_files",
]
