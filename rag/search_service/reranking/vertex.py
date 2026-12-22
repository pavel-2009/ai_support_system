"""Vertex AI reranker module."""

import asyncio
from typing import Dict, Iterable, List, Optional, Set

from google.cloud import discoveryengine_v1 as discoveryengine

from rag.exceptions import RAGRerankError
from rag.schemas.retrieval import RetrievedChunk
from rag.search_service.reranking.base import BaseReranker


class VertexReranker(BaseReranker):
    """Vertex AI reranker."""

    def __init__(
        self,
        project_id: str,
        location: str = "global",
        model: str = "semantic-ranker-default@latest",
        min_score: Optional[float] = None,
    ):
        self.client = discoveryengine.RankServiceClient()
        self.rank_config = self.client.ranking_config_path(
            project=project_id,
            location=location,
            ranking_config="default_ranking_config",
        )
        self.model = model
        self.min_score = min_score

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
            for item in chunks_by_id.values()
        ]

        request = discoveryengine.RankRequest(
            ranking_config=self.rank_config,
            model=self.model,
            top_n=min(top_k, len(records)),
            query=query,
            records=records,
        )

        try:
            response = self.client.rank(request=request)
        except Exception as exc:
            raise RAGRerankError(f"Vertex AI rerank request failed: {exc}") from exc

        return self._format_response(
            records=response.records,
            chunks_by_id=chunks_by_id,
            top_k=top_k,
        )

    def _format_response(
        self,
        records: Iterable[discoveryengine.RankingRecord],
        chunks_by_id: Dict[str, RetrievedChunk],
        top_k: int,
    ) -> List[RetrievedChunk]:
        """Map Vertex ranking records back to sorted, deduplicated RetrievedChunk items."""
        reranked: List[RetrievedChunk] = []
        seen_ids: Set[str] = set()

        for rec in records:
            if not rec.id or rec.id in seen_ids:
                continue

            original = chunks_by_id.get(rec.id)
            if original is None:
                continue

            score = float(rec.score)
            if self.min_score is not None and score < self.min_score:
                continue

            seen_ids.add(rec.id)
            retrieval_score = (
                original.retrieval_score
                if original.retrieval_score is not None
                else original.score
            )
            reranked.append(
                original.model_copy(
                    update={
                        "score": score,
                        "retrieval_score": retrieval_score,
                        "rerank_score": score,
                    }
                )
            )

        reranked.sort(key=lambda item: item.score, reverse=True)
        return reranked[:top_k]
