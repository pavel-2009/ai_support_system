"""RAG retrieval module."""

from typing import List

from rag.core.embedder import BaseEmbedder
from rag.core.parsing import QueryParser
from rag.core.repository import RAGRepository
from rag.schemas import RetrievedChunk, SearchQuery


class RAGRetrieval:
    """Orchestrates query parsing, embedding, and hybrid repository search."""

    def __init__(
        self,
        query_parser: QueryParser,
        embedder: BaseEmbedder,
        repository: RAGRepository,
    ) -> None:
        self.query_parser = query_parser
        self.embedder = embedder
        self.repository = repository

    async def retrieve(self, search_query: SearchQuery) -> List[RetrievedChunk]:
        """Retrieve context-relevant chunks for a raw search query."""
        if not search_query.text.strip():
            raise ValueError("Search query text cannot be empty")
        if search_query.top_k <= 0:
            raise ValueError("top_k must be positive")

        parsed_query = self.query_parser.parse(search_query)
        query_embedding = await self.embedder.embed_query(parsed_query.dense_text)

        return await self.repository.search(
            parsed_query=parsed_query,
            query_embedding=query_embedding,
        )
