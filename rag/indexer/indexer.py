"""RAG indexer orchestrator"""

import logging

from app.app.core.config import settings
from rag.core.embedder.gemini import GeminiEmbedder
from rag.core.repository.rag_repository import RAGRepository
from rag.indexer.chunking.chunker import RAGChunker
from rag.indexer.discovery.discovery import discover_files
from rag.indexer.parsers.parser import parse_file


logger = logging.getLogger(__name__)


class RAGIndexer:
    """RAG indexer"""

    def __init__(
        self,
        rag_repository: RAGRepository,
        rag_chunker: RAGChunker,
        rag_embedder: GeminiEmbedder,
    ):
        self._rag_repository = rag_repository
        self._rag_chunker = rag_chunker
        self._rag_embedder = rag_embedder

    
    def index_documents(self) -> None:
        """Index RAG documents"""
        
        # Find all rag files
        rag_files = discover_files()
        if not rag_files:
            logger.info("No RAG files found.")
            return
        logger.info(f"Found {len(rag_files)} RAG files.")

        for file in rag_files:
            try:
                self._process_doc(file)
            except Exception as e:
                logger.error(f"Failed to process {file}: {e}")


    def _process_doc(self, file_path: str) -> None:
        """Process a single document"""
        # Parse the document
        document = parse_file(file_path)
        
        # Chunk the document
        chunks = self._rag_chunker.chunk(document)
        
        # Embed the chunks
        embeddings = self._rag_embedder.embed_documents(chunks)
        
        # Store the chunks in the repository
        self._rag_repository.upsert_document(document, embeddings)

        logger.info(f"Processed document: {file_path}")
