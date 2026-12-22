"""Base reranker module."""

from typing import List, Protocol

from rag.schemas.reranking import SearchResponse
from rag.schemas.retrieval import RetrievedChunk


class BaseReranker(Protocol):
    """Base protocol for rerankers."""

    async def rerank(
        self,
        query: str,
        chunks: List[RetrievedChunk],
        top_k: int,
    ) -> SearchResponse:
        """Rerank retrieved chunks for a query and return a SearchResponse."""
        ...
