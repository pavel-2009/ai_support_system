"""Vertex AI reranker module."""

from typing import List
import asyncio

from google.cloud import discoveryengine_v1 as discoveryengine

from rag.search_service.reranking.base import BaseReranker
from rag.schemas.reranking import SearchResult, SearchResponse


class VertexReranker(BaseReranker):
    """Vertex AI reranker."""

    def __init__(
        self,
        project_id: str,
        location: str = "global",
        model: str = "semantic-ranker-default@latest"
    ):
        self.client = discoveryengine.RankServiceClient()
        self.rank_config = self.client.ranking_config_path(
            project=project_id,
            location=location,
            ranking_config="default_ranking_config",
        )
        self.model = model
    
    async def rerank(self, query: str, documents: List[SearchResult], top_k: int) -> List[SearchResult]:
        """Rerank documents."""
        return asyncio.to_thread(self._rerank_sync, documents, top_k)
