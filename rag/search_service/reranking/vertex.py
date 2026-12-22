"""Vertex AI reranker module."""

import asyncio
from typing import List

from google.cloud import discoveryengine_v1 as discoveryengine

from rag.schemas.retrieval import RetrievedChunk
from rag.search_service.reranking.base import BaseReranker


class VertexReranker(BaseReranker):
    """Vertex AI reranker."""

    def __init__(
        self,
        project_id: str,
        location: str = "global",
        model: str = "semantic-ranker-default@latest",
    ):
        self.client = discoveryengine.RankServiceClient()
        self.rank_config = self.client.ranking_config_path(
            project=project_id,
            location=location,
            ranking_config="default_ranking_config",
        )
        self.model = model

    async def rerank(
        self,
        query: str,
        chunks: List[RetrievedChunk],
        top_k: int,
    ) -> List[RetrievedChunk]:
        """Rerank retrieved chunks."""
        return await asyncio.to_thread(self._rerank_sync, query, chunks, top_k)

    def _rerank_sync(
        self,
        query: str,
        chunks: List[RetrievedChunk],
        top_k: int,
    ) -> List[RetrievedChunk]:
        """Sync reranking."""
        if not chunks:
            return []

        if not query.strip():
            raise ValueError("Query is required for reranking")

        if top_k <= 0:
            raise ValueError("top_k must be greater than 0")

        chunks_by_id = {item.chunk.id: item for item in chunks}
        records = [
            discoveryengine.RankingRecord(
                id=item.chunk.id,
                title=str(item.chunk.metadata.get("title", "")),
                content=item.chunk.text,
            )
            for item in chunks
        ]

        request = discoveryengine.RankRequest(
            ranking_config=self.rank_config,
            model=self.model,
            top_n=min(top_k, len(records)),
            query=query,
            records=records,
        )
        
        response = self.client.rank(request=request)

        result = []

        for rec in response.records:
            original = chunks_by_id.get(rec.id)
            if original is None:
                continue
            
            new_score = float(rec.score)
            result.append(original.model_copy(
                update={
                    "score": new_score,
                    "retrieval_score": (
                        original.retrieval_score
                        if original.retrieval_score is not None
                        else original.score
                    ),
                    "rerank_score": new_score,
                }
            ))

        return result