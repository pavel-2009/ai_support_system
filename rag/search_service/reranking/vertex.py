"""Vertex AI reranker module."""

from typing import List

from rag.search_service.reranking.base import BaseReranker
from rag.schemas.reranking import SearchResult, SearchResponse


class VertexReranker(BaseReranker):
    """Vertex AI reranker."""
    
    async def rerank(self, query: str, documents: List[SearchResult]) -> List[SearchResult]:
        """Rerank documents."""
        raise NotImplementedError
