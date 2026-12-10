"""RAG chunking utilities."""

from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.schemas import RAGChunk


class RAGChunker:
    """RAG chunker."""

    def __init__(self, chunk_size: int = 1300, chunk_overlap: int = 200):
        """Initialize RAG chunker."""
        self.text_splitter = RecursiveCharacterTextSplitter(separators=["\n\n", "\n", ".", " "],)
