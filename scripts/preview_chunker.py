"""Mini script to preview chunker output"""

from rag.indexer.discovery.discovery import discover_files
from rag.indexer.parsers.parser import parse_file
from rag.indexer.chunking.chunker import RAGChunker


def main() -> None:
    docs = [parse_file(file_path) for file_path in discover_files()]
    chunks = RAGChunker().chunk_documents(docs)
    print(f"Chunks count: {len(chunks)}")


if __name__ == "__main__":
    main()
