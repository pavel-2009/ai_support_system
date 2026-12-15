"""CLI entrypoint for running the RAG indexer (`python -m rag.indexer`)."""

import asyncio
import logging

try:
    from app.core.uow import UnitOfWork
    from app.db import async_session, engine
except ModuleNotFoundError:
    from app.app.core.uow import UnitOfWork
    from app.app.db import async_session, engine

from rag.core.embedder import GeminiEmbedder
from rag.core.repository import RAGRepository
from rag.indexer.chunking.chunker import RAGChunker
from rag.indexer.indexer import RAGIndexer


async def run_indexing() -> None:
    """Index knowledge base documents and commit changes."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        async with UnitOfWork(async_session) as uow:
            indexer = RAGIndexer(
                rag_repository=RAGRepository(uow.session),
                rag_chunker=RAGChunker(),
                rag_embedder=GeminiEmbedder(),
            )
            await indexer.index_documents()
    finally:
        await engine.dispose()


def main() -> None:
    asyncio.run(run_indexing())


if __name__ == "__main__":
    main()
