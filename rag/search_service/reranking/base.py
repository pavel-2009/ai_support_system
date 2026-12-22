"""Base reranker module."""

from typing import List, Protocol

from rag.schemas.reranking import SearchResult


class BaseReranker(Protocol):
    """Base protocol for rerankers."""

    async def rerank(self, query: str, documents: List[SearchResult], top_k: int) -> List[SearchResult]:
        """Rerank search result items for a query."""
        ...
