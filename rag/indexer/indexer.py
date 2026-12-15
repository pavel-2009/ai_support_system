"""RAG indexer orchestrator"""

from rag.core.embedder.gemini import GeminiEmbedder
from rag.core.repository.rag_repository import RAGRepository
from rag.indexer.chunking.chunker import RAGChunker
from rag.indexer.discovery.discovery import find_rag_files
from rag.indexer.parsers.parser import RAGParser


class RAGIndexer:
    """RAG indexer"""

    def __init__(
        self,
        rag_repository: RAGRepository,
        rag_parser: RAGParser,
        rag_chunker: RAGChunker,
        rag_embedder: GeminiEmbedder,
    ):
        self._rag_repository = rag_repository
        self._rag_parser = rag_parser
        self._rag_chunker = rag_chunker
        self._rag_embedder = rag_embedder

    
