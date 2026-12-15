"""Mini script to preview chunker output"""

from rag.indexer.discovery import discover_files
from rag.indexer.parsers import parse_files
from rag.indexer.chunking.chunker import RAGChunker


def main() -> None:
    docs = parse_files(discover_files())
    chunks = RAGChunker().chunk_documents(docs)
    print(f"Chunks count: {len(chunks)}")


if __name__ == "__main__":
    main()
