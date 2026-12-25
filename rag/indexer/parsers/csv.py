"""CSV parser for indexer."""

import csv
import pathlib
from typing import Dict, List
import uuid

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import RAGParser, format_structured_block, humanize_identifier
from rag.schemas.document import RAGBlock, RAGDocument

_CHUNK_SIZE = 3


class CSVParser(RAGParser):
    """CSV parser grouping rows into small blocks with column names."""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parse CSV file into blocks of up to 3 rows with column names."""
        file_path = pathlib.Path(path)

        try:
            with open(file_path, mode="r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f, delimiter=",")
                if not reader.fieldnames:
                    raise RAGParseError(f"Empty CSV header in {file_path}")

                column_names = [self._normalize_column_name(col) for col in reader.fieldnames]
                reader.fieldnames = column_names
                rows = [
                    {k: v for k, v in row.items() if k is not None}
                    for row in reader
                ]
        except RAGParseError:
            raise
        except Exception as exc:
            raise RAGParseError(f"Error parsing CSV file {file_path}: {exc}") from exc

        if not rows:
            raise RAGParseError(f"Empty CSV file {file_path}")

        document_id = str(uuid.uuid4())
        doc_title = humanize_identifier(file_path.stem)
        blocks: List[RAGBlock] = []

        for idx in range(0, len(rows), _CHUNK_SIZE):
            chunk = rows[idx : idx + _CHUNK_SIZE]
            row_start = idx + 1
            row_end = idx + len(chunk)
            section = f"rows_{row_start}_{row_end}"
            text = self._format_chunk(file_path.stem, chunk)
            blocks.append(
                self._make_block(
                    document_id,
                    file_path,
                    text,
                    block_type="csv_rows",
                    section=section,
                    title=f"{doc_title} (rows {row_start}-{row_end})",
                    row_start=row_start,
                    row_end=row_end,
                    columns=column_names,
                )
            )

        return self._make_document(
            document_id,
            file_path,
            blocks,
            doc_type="csv",
            title=doc_title,
            columns=column_names,
            row_count=len(rows),
        )

    @staticmethod
    def _normalize_column_name(name: str) -> str:
        return " ".join(name.strip().split())

    @staticmethod
    def _format_chunk(table_name: str, chunk: List[Dict[str, str]]) -> str:
        return format_structured_block(table_name, chunk)
