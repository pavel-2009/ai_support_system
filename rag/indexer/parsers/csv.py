"""CSV parser for indexer"""

import csv
import pathlib
from typing import List, Optional, Tuple
import uuid

from rag.exceptions import RAGParseError
from rag.indexer.parsers.base import RAGParser, normalize_text_for_bge
from rag.schemas import RAGBlock, RAGDocument


class CSVParser(RAGParser):
    """CSV parser"""

    def parse(self, path: pathlib.Path | str) -> RAGDocument:
        """Parsing CSV tables into blocks of 2-3 rows with repeating columns names"""

        file_path = pathlib.Path(path)

        try:
            with open(file_path, mode="r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f, mode='r', delimiter=',')
                
                # Normalize column names
                column_names = [self._normalize_column_name(col) for col in reader.fieldnames]
                reader.fieldnames = column_names

                rows = list(reader)

                if not rows:
                    raise RAGParseError("Empty CSV")

                blocks: List[RAGBlock] = []

                for idx in range(0, len(rows), 3):
                    chunk = rows[idx: idx + 3]
                    table_text = self._convert_chunk_to_text(chunk, column_names)
                    
                    block = self._create_block(column_names, chunk, table_text, idx, file_path)
