"""JSONL parser for indexer using jsonlines."""

import pathlib
from typing import List
import uuid

import jsonlines

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import (
    RAGParser,
    extract_block_title,
    extract_section_name,
    format_structured_block,
    humanize_identifier,
)
from rag.schemas.document import RAGBlock, RAGDocument


class JSONLParser(RAGParser):
    """JSONL parser creating one RAGBlock per JSON line."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse JSONL file and return RAGDocument."""
        file_path = pathlib.Path(path)
        document_id = str(uuid.uuid4())
        doc_title = humanize_identifier(file_path.stem)
        blocks: List[RAGBlock] = []

        try:
            with jsonlines.open(file_path, mode="r") as reader:
                for line_number, obj in enumerate(reader.iter(skip_empty=True), start=1):
                    section = extract_section_name(obj, f"line_{line_number}")
                    title = extract_block_title(obj, doc_title, section)
                    blocks.append(
                        self._make_block(
                            document_id,
                            file_path,
                            format_structured_block(section, obj),
                            block_type="jsonl_record",
                            section=section,
                            title=title,
                            line_number=line_number,
                        )
                    )
        except jsonlines.InvalidLineError as exc:
            raise RAGParseError(f"Error parsing JSONL file {file_path}: {exc}") from exc
        except Exception as exc:
            raise RAGParseError(f"Failed to read JSONL file {file_path}: {exc}") from exc

        return self._make_document(document_id, file_path, blocks, doc_type="jsonl", title=doc_title)
