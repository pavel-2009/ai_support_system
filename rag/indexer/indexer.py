"""RAG indexer orchestrator"""

import logging

from rag.core.embedder.gemini import GeminiEmbedder
from rag.core.repository.rag_repository import RAGRepository
from rag.indexer.chunking.chunker import RAGChunker
from rag.indexer.discovery.discovery import find_rag_files
from rag.indexer.parsers.parser import RAGParser


logger = logging.getLogger(__name__)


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

    
    def index_documents(self) -> None:
        """Index RAG documents"""
        
        # Find all rag files
        rag_files = find_rag_files()
        if not rag_files:
            logger.info("No RAG files found.")
            return
        logger.info(f"Found {len(rag_files)} RAG files.")

        # 
