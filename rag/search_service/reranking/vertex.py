"""Vertex AI reranker module."""

import asyncio
from typing import Dict, Iterable, List, Optional, Set

from google.api_core import exceptions as gcp_exceptions
from google.api_core.client_options import ClientOptions
from google.cloud import discoveryengine_v1 as discoveryengine
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings

from rag.exceptions import RAGRerankError
from rag.schemas.reranking import SearchResponse, SearchResult
from rag.schemas.retrieval import RetrievedChunk
from rag.search_service.reranking.base import BaseReranker


def _is_retryable_rerank_error(error: BaseException) -> bool:
    """Return True for transient RPC/network errors, False for permanent 4xx client errors."""
    if isinstance(error, gcp_exceptions.ResourceExhausted):
        return True
    if isinstance(error, gcp_exceptions.ClientError):
        return False
    return isinstance(error, Exception)


class VertexReranker(BaseReranker):
    """Vertex AI Discovery Engine reranker."""

    def __init__(
        self,
        project_id: str = "project-25da66b7-efb0-4357-a5e",
        location: str = settings.RAG_RERANK_LOCATION,
        model: str = settings.RAG_RERANK_MODEL,
        timeout: float = settings.RAG_RERANK_TIMEOUT,
        retry_attempts: int = settings.RAG_RERANK_RETRY_ATTEMPTS,
        min_score: Optional[float] = settings.RAG_RERANK_MIN_SCORE,
    ) -> None:
        if not project_id or not project_id.strip():
            raise ValueError("project_id is required")
        if not location or not location.strip():
            raise ValueError("location is required")
        if not model or not model.strip():
            raise ValueError("model is required")
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        if retry_attempts <= 0:
            raise ValueError("retry_attempts must be positive")

        client_options = (
            None
            if location == "global"
            else ClientOptions(api_endpoint=f"{location}-discoveryengine.googleapis.com")
        )
        self.client = (
            discoveryengine.RankServiceClient()
            if client_options is None
            else discoveryengine.RankServiceClient(client_options=client_options)
        )
        self.rank_config = self.client.ranking_config_path(
            project=project_id,
            location=location,
            ranking_config="default_ranking_config",
        )
        self.location = location
        self.model = model
        self.timeout = timeout
        self.retry_attempts = retry_attempts
        self.min_score = min_score

    async def rerank(
        self,
        query: str,
        chunks: List[RetrievedChunk],
        top_k: int,
    ) -> SearchResponse:
        """Rerank retrieved chunks and return a SearchResponse."""
        if not query or not query.strip():
            raise ValueError("Query is required for reranking")
        if top_k <= 0:
            raise ValueError("top_k must be greater than 0")

        if not chunks:
            return SearchResponse(
                query=query,
                results=[],
                total_candidates=0,
                reranked=False,
                expanded_blocks_count=0,
            )

        chunks_by_id: Dict[str, RetrievedChunk] = {}
        for item in chunks:
            chunks_by_id.setdefault(item.chunk.id, item)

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
            response = await self._call_rank(request)
        except RAGRerankError:
            raise
        except Exception as exc:
            raise RAGRerankError(f"Vertex AI rerank request failed: {exc}") from exc

        results = self._format_results(
            records=response.records,
            chunks_by_id=chunks_by_id,
            top_k=top_k,
        )
        return SearchResponse(
            query=query,
            results=results,
            total_candidates=len(chunks),
            reranked=True,
            expanded_blocks_count=0,
        )

    async def _call_rank(
        self,
        request: discoveryengine.RankRequest,
    ) -> discoveryengine.RankResponse:
        """Execute RankServiceClient.rank in a worker thread with configured timeout and retries."""
        retryer = AsyncRetrying(
            stop=stop_after_attempt(self.retry_attempts),
            wait=wait_exponential(multiplier=0.5, max=2.0),
            retry=retry_if_exception(_is_retryable_rerank_error),
            reraise=True,
        )
        async for attempt in retryer:
            with attempt:
                return await asyncio.to_thread(
                    self.client.rank,
                    request=request,
                    retry=None,
                    timeout=self.timeout,
                )
        raise RAGRerankError("Vertex AI rerank request exited without response")

    def _format_results(
        self,
        records: Iterable[discoveryengine.RankingRecord],
        chunks_by_id: Dict[str, RetrievedChunk],
        top_k: int,
    ) -> List[SearchResult]:
        """Map Vertex ranking records to sorted, score-filtered, deduplicated SearchResult items."""
        results: List[SearchResult] = []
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
            results.append(
                SearchResult(
                    document_id=original.chunk.document_id,
                    block_id=original.chunk.block_id,
                    chunk_ids=[original.chunk.id],
                    text=original.chunk.text,
                    score=score,
                    retrieval_score=original.score,
                    rerank_score=score,
                    is_full_block=False,
                    metadata=dict(original.chunk.metadata),
                )
            )

        results.sort(key=lambda item: item.score, reverse=True)
        return results[:top_k]
