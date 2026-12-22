"""Base reranker module"""

from typing import List, Protocol

from rag.schemas.retrieval import SearchResult


class BaseReranker(Protocol):
    """Base class for reranker."""
    def __init__(self):
        pass
    
    async def rerank(self, query: str, documents: List[SearchResult]) -> List[SearchResult]:
        """Rerank documents"""
        raise NotImplementedError
