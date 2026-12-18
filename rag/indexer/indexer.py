"""RAG indexer orchestrator"""

import logging
import pathlib
from typing import List, Optional

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings

from rag.core.embedder.base import BaseEmbedder
from rag.core.parsing import QueryParser
from rag.core.repository.rag_repository import RAGRepository
from rag.indexer.chunking.chunker import RAGChunker
from rag.indexer.discovery.discovery import discover_files
from rag.indexer.parsers.parser import parse_file
from rag.schemas.chunk import EmbeddedRAGChunk
from rag.schemas.document import RAGDocument


logger = logging.getLogger(__name__)


class RAGIndexer:
    """RAG indexer"""

    def __init__(
        self,
        rag_repository: RAGRepository,
        rag_chunker: RAGChunker,
        rag_embedder: BaseEmbedder,
        rag_parser: Optional[QueryParser] = None,
        batch_size: int = settings.RAG_BATCH_SIZE,
    ):
        self._rag_repository = rag_repository
        self._rag_chunker = rag_chunker
        self._rag_embedder = rag_embedder
        self._rag_parser = rag_parser or QueryParser()
        self._batch_size = batch_size

    async def index_documents(self) -> None:
        """Index RAG documents in batches of fixed size."""
        rag_files = discover_files()
        if not rag_files:
            logger.info("No RAG files found.")
            return
        logger.info(f"Found {len(rag_files)} RAG files.")

        total_documents = 0
        total_chunks = 0
        failed_batches = 0

        for start in range(0, len(rag_files), self._batch_size):
            batch = rag_files[start : start + self._batch_size]
            logger.info(f"Processing batch {start}-{start + len(batch)} ({len(batch)} files).")
            try:
                docs_count, chunks_count = await self._process_batch(batch)
                total_documents += docs_count
                total_chunks += chunks_count
            except Exception as e:
                failed_batches += 1
                await self._rag_repository.session.rollback()
                logger.exception(f"Failed to process batch {start}-{start + len(batch)}: {e}")

        logger.info(
            f"RAG indexing finished: {total_documents} documents, "
            f"{total_chunks} chunks, {failed_batches} failed batches."
        )

    async def _process_batch(self, file_paths: List[pathlib.Path]) -> tuple[int, int]:
        """Parse, chunk, extract sparse features, embed, and store a batch of files."""
        # 1. Parse all files of the batch
        documents: List[RAGDocument] = []
        for file_path in file_paths:
            try:
                documents.append(parse_file(file_path))
            except Exception as e:
                logger.error(f"Failed to parse {file_path}: {e}")
        if not documents:
            logger.warning("No documents parsed in batch; skipping.")
            return 0, 0

        # 2. Chunk all documents
        chunks = self._rag_chunker.chunk_documents(documents)
        logger.info(f"Created {len(chunks)} chunks from {len(documents)} documents; generating embeddings...")

        # 3. Embed all chunks and extract canonical entities + FTS terms
        embeddings = await self._rag_embedder.embed_texts([chunk.text for chunk in chunks])
        embedded_chunks: List[EmbeddedRAGChunk] = []
        for chunk, embedding in zip(chunks, embeddings, strict=True):
            entities, fts_terms = self._rag_parser.parse_chunk(chunk.text)
            embedded_chunks.append(
                EmbeddedRAGChunk(
                    chunk=chunk,
                    embedding=embedding,
                    entities=entities,
                    fts_terms=fts_terms,
                )
            )

        # 4. Store documents and chunks in a single call
        await self._rag_repository.upsert_documents(documents, embedded_chunks)

        logger.info(f"Indexed {len(documents)} documents, {len(embedded_chunks)} chunks.")
        return len(documents), len(embedded_chunks)


async def run_indexing() -> None:
    """Index knowledge base documents within a UnitOfWork transaction."""
    try:
        from app.core.uow import UnitOfWork
        from app.db import async_session, engine
    except ModuleNotFoundError:
        from app.app.core.uow import UnitOfWork
        from app.app.db import async_session, engine

    from rag.core.embedder import GeminiEmbedder

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logger.info("Starting RAG indexing.")
    try:
        async with UnitOfWork(async_session) as uow:
            indexer = RAGIndexer(
                rag_repository=RAGRepository(uow.session),
                rag_chunker=RAGChunker(),
                rag_embedder=GeminiEmbedder(),
                rag_parser=QueryParser(),
            )
            await indexer.index_documents()
    finally:
        await engine.dispose()
