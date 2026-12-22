"""Mini script for testing RAG retrieval + Vertex AI reranking."""

import asyncio
import os
import pathlib
import sys

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT_DIR), str(ROOT_DIR / "app")]

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:password@localhost:5432/mydatabase",
)
os.environ.setdefault(
    "GOOGLE_APPLICATION_CREDENTIALS",
    str(ROOT_DIR / "secrets" / "gcp-key.json"),
)

from app.db import async_session, engine  # noqa: E402
from rag.core.embedder import GeminiEmbedder  # noqa: E402
from rag.core.parsing import QueryParser  # noqa: E402
from rag.core.repository import RAGRepository  # noqa: E402
from rag.schemas import SearchQuery  # noqa: E402
from rag.search_service.reranking import VertexReranker  # noqa: E402
from rag.search_service.retrieval import RAGRetrieval  # noqa: E402

PROJECT_ID = "project-25da66b7-efb0-4357-a5e"
QUERY = (
    "Переезжаем в европейскую резидентность данных на Python SDK: почему при запросах в /v1/track "
    "с заголовком X-API-Key возвращается 410, а на приёмнике с взаимным TLS падает несовпадение "
    "подписи вебхука во время 12-часового окна ротации whsec_?"
)


async def main() -> None:
    try:
        async with async_session() as session:
            retrieval = RAGRetrieval(
                query_parser=QueryParser(),
                embedder=GeminiEmbedder(project_id=PROJECT_ID),
                repository=RAGRepository(session),
            )
            chunks = await retrieval.retrieve(SearchQuery(text=QUERY, top_k=10))

        print(f"Retrieved: {len(chunks)} chunks")
        for i, item in enumerate(chunks, 1):
            print(f"  {i}. score={item.score:.5f} | id={item.chunk.id} | {item.chunk.text[:80]!r}")

        reranker = VertexReranker(project_id=PROJECT_ID)
        response = await reranker.rerank(query=QUERY, chunks=chunks, top_k=5)

        print(f"\nReranked: {len(response.results)} results (reranked={response.reranked})")
        for i, res in enumerate(response.results, 1):
            print(f"  {i}. score={res.score:.4f} | chunks={res.chunk_ids} | {res.text[:80]!r}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
