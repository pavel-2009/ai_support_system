"""Mini script to preview chunker output"""

import os

from rag.indexer.parsers import Parser, parse_file
from rag.indexer.chunking.chunker import RAGChunker


def main() -> None:
    files = Parser().discover_files()

    sample_files = []
    for file_path in files:
        sample_files.append(file_path)

    docs = []

    for file_path in sample_files:
        doc = parse_file(file_path)
        docs.append(doc)

    chunks = RAGChunker().chunk_documents(docs)
    print(f"Chunks count: {len(chunks)}")


if __name__ == "__main__":
    main()
