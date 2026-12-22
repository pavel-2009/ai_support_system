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


def _preview(text: str, limit: int = 90) -> str:
    compact = " ".join(text.split())
    return compact if len(compact) <= limit else f"{compact[:limit]}..."


async def main() -> None:
    from app.core.config import settings
    from app.db import async_session, engine
    from rag.core.embedder import GeminiEmbedder
    from rag.core.parsing import QueryParser
    from rag.core.repository import RAGRepository
    from rag.schemas import SearchQuery
    from rag.search_service import RAGRetrieval, VertexReranker

    project_id = "project-25da66b7-efb0-4357-a5e"
    top_k = 5
    candidates_k = min(
        max(top_k * settings.RAG_CANDIDATES_MULTIPLIER, settings.RAG_MIN_CANDIDATES),
        settings.RAG_MAX_CANDIDATES,
    )
    query = (
        "Переезжаем в европейскую резидентность данных на Python SDK: почему при запросах в /v1/track "
        "с заголовком X-API-Key возвращается 410, а на приёмнике с взаимным TLS падает несовпадение "
        "подписи вебхука во время 12-часового окна ротации whsec_?"
    )

    try:
        async with async_session() as session:
            retrieval = RAGRetrieval(
                query_parser=QueryParser(),
                embedder=GeminiEmbedder(project_id=project_id),
                repository=RAGRepository(session),
            )
            chunks = await retrieval.retrieve(SearchQuery(text=query, top_k=candidates_k))

        print(f"Retrieved: {len(chunks)}/{candidates_k} candidates")
        for idx, item in enumerate(chunks, start=1):
            source = item.chunk.metadata.get("source", item.chunk.document_id)
            print(
                f"  {idx:2d}. rrf={item.score:.5f} | source={source} | {_preview(item.chunk.text)}"
            )

        reranker = VertexReranker(project_id=project_id)
        response = await reranker.rerank(query=query, chunks=chunks, top_k=top_k)

        print(
            f"\nReranked: {len(response.results)}/{response.total_candidates} "
            f"(model={reranker.model}, min_score={reranker.min_score})"
        )
        for idx, res in enumerate(response.results, start=1):
            source = res.metadata.get("source", res.document_id)
            expand_mark = " [expand]" if res.score >= settings.RAG_RERANK_BLOCK_EXPAND_THRESHOLD else ""
            ret_score = f"{res.retrieval_score:.5f}" if res.retrieval_score is not None else "n/a"
            print(
                f"  {idx:2d}. rerank={res.score:.4f} (rrf={ret_score}){expand_mark} "
                f"| source={source} | {_preview(res.text)}"
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
