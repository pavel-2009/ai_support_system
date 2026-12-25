"""TOML parser for indexer."""

import pathlib
import tomllib
from typing import Any, Dict, List
import uuid

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import (
    RAGParser,
    extract_block_title,
    format_structured_block,
    humanize_identifier,
)
from rag.schemas.document import RAGBlock, RAGDocument


class TOMLParser(RAGParser):
    """TOML parser."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse TOML file and return RAGDocument."""
        file_path = pathlib.Path(path)

        try:
            with open(file_path, "rb") as f:
                data = tomllib.load(f)
        except Exception as exc:
            raise RAGParseError(f"Failed to parse TOML file {file_path}: {exc}") from exc

        document_id = str(uuid.uuid4())
        doc_title = humanize_identifier(file_path.stem)
        blocks: List[RAGBlock] = []
        root_scalars: Dict[str, Any] = {}

        for key, value in data.items():
            if not isinstance(value, dict):
                root_scalars[key] = value
                continue

            blocks.append(
                self._make_block(
                    document_id,
                    file_path,
                    format_structured_block(key, value),
                    block_type="toml_section",
                    section=key,
                    title=extract_block_title(value, doc_title, key),
                )
            )

        if root_scalars:
            blocks.insert(
                0,
                self._make_block(
                    document_id,
                    file_path,
                    format_structured_block("root", root_scalars),
                    block_type="toml_root",
                    section="root",
                    title=doc_title,
                ),
            )

        return self._make_document(document_id, file_path, blocks, doc_type="toml", title=doc_title)
