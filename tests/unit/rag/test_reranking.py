"""Unit tests for RAG reranking contracts, edge cases, and error handling."""

from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

from google.api_core import exceptions as gcp_exceptions
import pytest

from app.core.config import settings
from rag.exceptions import RAGRerankError
from rag.schemas import RAGChunk, RetrievedChunk, SearchResponse, SearchResult
from rag.search_service.reranking import BaseReranker, VertexReranker


def _make_retrieved_chunk(
    chunk_id: str = "chunk-1",
    *,
    doc_id: str = "doc-1",
    block_id: str = "block-1",
    text: str = "Sample chunk content",
    score: float = 0.03,
    metadata: Optional[dict[str, Any]] = None,
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=RAGChunk(
            id=chunk_id,
            block_id=block_id,
            document_id=doc_id,
            chunk_index=0,
            text=text,
            metadata=metadata if metadata is not None else {"title": "Auth Guide", "source": "guides/auth.md"},
        ),
        score=score,
    )


def _make_rank_response(records: list[tuple[str, float]]) -> SimpleNamespace:
    return SimpleNamespace(
        records=[SimpleNamespace(id=rec_id, score=score) for rec_id, score in records]
    )


def _build_reranker(**kwargs: Any) -> tuple[VertexReranker, MagicMock, MagicMock]:
    with patch("rag.search_service.reranking.vertex.discoveryengine.RankServiceClient") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.ranking_config_path.side_effect = (
            lambda project, location, ranking_config: (
                f"projects/{project}/locations/{location}/rankingConfigs/{ranking_config}"
            )
        )
        mock_client_cls.return_value = mock_client

        params: dict[str, Any] = {"project_id": "test-project", **kwargs}
        reranker = VertexReranker(**params)
    return reranker, mock_client, mock_client_cls


def test_vertex_reranker_implements_base_reranker_protocol_and_uses_settings_defaults() -> None:
    reranker, _, mock_client_cls = _build_reranker()

    assert isinstance(reranker, BaseReranker)
    assert reranker.model == settings.RAG_RERANK_MODEL
    assert reranker.location == settings.RAG_RERANK_LOCATION
    assert reranker.timeout == settings.RAG_RERANK_TIMEOUT
    assert reranker.retry_attempts == settings.RAG_RERANK_RETRY_ATTEMPTS
    assert reranker.min_score == settings.RAG_RERANK_MIN_SCORE
    assert reranker.rank_config == "projects/test-project/locations/global/rankingConfigs/default_ranking_config"
    mock_client_cls.assert_called_once_with()


def test_vertex_reranker_configures_regional_endpoint_for_non_global_location() -> None:
    reranker, _, mock_client_cls = _build_reranker(location="eu")

    assert reranker.location == "eu"
    assert reranker.rank_config == "projects/test-project/locations/eu/rankingConfigs/default_ranking_config"
    called_kwargs = mock_client_cls.call_args.kwargs
    assert called_kwargs["client_options"].api_endpoint == "eu-discoveryengine.googleapis.com"


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        {"project_id": ""},
        {"project_id": "   "},
        {"location": ""},
        {"model": "   "},
        {"timeout": 0.0},
        {"timeout": -1.0},
        {"retry_attempts": 0},
        {"retry_attempts": -2},
    ],
)
def test_vertex_reranker_rejects_invalid_init_params(bad_kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _build_reranker(**bad_kwargs)


async def test_rerank_returns_sorted_search_response_matching_contract() -> None:
    reranker, mock_client, _ = _build_reranker(min_score=0.25)
    chunks = [
        _make_retrieved_chunk("c-1", doc_id="d-1", block_id="b-1", text="First chunk", score=0.032),
        _make_retrieved_chunk("c-2", doc_id="d-2", block_id="b-2", text="Second chunk", score=0.025),
        _make_retrieved_chunk("c-3", doc_id="d-3", block_id="b-3", text="Low score chunk", score=0.020),
    ]
    # Return records out of order + one below min_score (0.10 < 0.25)
    mock_client.rank.return_value = _make_rank_response(
        [("c-1", 0.55), ("c-2", 0.91), ("c-3", 0.10)]
    )

    response = await reranker.rerank(query="webhook signature mismatch", chunks=chunks, top_k=2)

    assert isinstance(response, SearchResponse)
    assert response.query == "webhook signature mismatch"
    assert response.total_candidates == 3
    assert response.reranked is True
    assert response.expanded_blocks_count == 0
    assert len(response.results) == 2

    first, second = response.results
    assert isinstance(first, SearchResult)
    assert first.chunk_ids == ["c-2"]
    assert first.document_id == "d-2"
    assert first.block_id == "b-2"
    assert first.text == "Second chunk"
    assert first.score == pytest.approx(0.91)
    assert first.rerank_score == pytest.approx(0.91)
    assert first.retrieval_score == pytest.approx(0.025)
    assert first.is_full_block is False

    assert second.chunk_ids == ["c-1"]
    assert second.score == pytest.approx(0.55)
    assert second.retrieval_score == pytest.approx(0.032)

    mock_client.rank.assert_called_once()
    call_kwargs = mock_client.rank.call_args.kwargs
    assert call_kwargs["retry"] is None
    assert call_kwargs["timeout"] == settings.RAG_RERANK_TIMEOUT
    request = call_kwargs["request"]
    assert request.query == "webhook signature mismatch"
    assert request.model == settings.RAG_RERANK_MODEL
    assert request.top_n == 2
    assert [r.id for r in request.records] == ["c-1", "c-2", "c-3"]


async def test_rerank_empty_chunks_returns_unranked_empty_response_without_api_call() -> None:
    reranker, mock_client, _ = _build_reranker()

    response = await reranker.rerank(query="reset api key", chunks=[], top_k=5)

    assert response == SearchResponse(
        query="reset api key",
        results=[],
        total_candidates=0,
        reranked=False,
        expanded_blocks_count=0,
    )
    mock_client.rank.assert_not_called()


@pytest.mark.parametrize("invalid_query", ["", "   ", "\n\t"])
async def test_rerank_raises_value_error_on_empty_query(invalid_query: str) -> None:
    reranker, mock_client, _ = _build_reranker()

    with pytest.raises(ValueError, match="Query is required"):
        await reranker.rerank(query=invalid_query, chunks=[_make_retrieved_chunk()], top_k=5)

    mock_client.rank.assert_not_called()


@pytest.mark.parametrize("invalid_top_k", [0, -1, -50])
async def test_rerank_raises_value_error_on_non_positive_top_k(invalid_top_k: int) -> None:
    reranker, mock_client, _ = _build_reranker()

    with pytest.raises(ValueError, match="top_k must be greater than 0"):
        await reranker.rerank(query="valid query", chunks=[_make_retrieved_chunk()], top_k=invalid_top_k)

    mock_client.rank.assert_not_called()


async def test_rerank_deduplicates_chunks_and_ignores_unknown_or_empty_record_ids() -> None:
    reranker, mock_client, _ = _build_reranker(min_score=None)
    # Duplicate chunk id in input: first occurrence (higher retrieval score 0.05) should be preserved
    chunks = [
        _make_retrieved_chunk("dup-1", text="Primary text", score=0.05),
        _make_retrieved_chunk("dup-1", text="Duplicate text", score=0.01),
    ]
    mock_client.rank.return_value = _make_rank_response(
        [("", 0.99), ("unknown-id", 0.95), ("dup-1", 0.80), ("dup-1", 0.75)]
    )

    response = await reranker.rerank(query="test query", chunks=chunks, top_k=5)

    assert response.total_candidates == 2
    assert len(response.results) == 1
    assert response.results[0].chunk_ids == ["dup-1"]
    assert response.results[0].retrieval_score == pytest.approx(0.05)
    assert response.results[0].score == pytest.approx(0.80)
    # top_n is capped by unique records count (1 < top_k=5)
    assert mock_client.rank.call_args.kwargs["request"].top_n == 1


async def test_rerank_retries_transient_error_and_succeeds() -> None:
    reranker, mock_client, _ = _build_reranker(retry_attempts=2)
    mock_client.rank.side_effect = [
        gcp_exceptions.ServiceUnavailable("503 temporarily unavailable"),
        _make_rank_response([("chunk-1", 0.88)]),
    ]

    with patch("asyncio.sleep", new=AsyncMock()):
        response = await reranker.rerank(
            query="retry query",
            chunks=[_make_retrieved_chunk("chunk-1")],
            top_k=3,
        )

    assert len(response.results) == 1
    assert response.results[0].score == pytest.approx(0.88)
    assert mock_client.rank.call_count == 2


async def test_rerank_wraps_exhausted_transient_error_into_rag_rerank_error() -> None:
    reranker, mock_client, _ = _build_reranker(retry_attempts=2)
    cause = gcp_exceptions.DeadlineExceeded("504 deadline exceeded")
    mock_client.rank.side_effect = cause

    with patch("asyncio.sleep", new=AsyncMock()):
        with pytest.raises(RAGRerankError, match="Vertex AI rerank request failed") as exc_info:
            await reranker.rerank(
                query="timeout query",
                chunks=[_make_retrieved_chunk("chunk-1")],
                top_k=3,
            )

    assert exc_info.value.__cause__ is cause
    assert mock_client.rank.call_count == 2


async def test_rerank_does_not_retry_permanent_client_error() -> None:
    reranker, mock_client, _ = _build_reranker(retry_attempts=3)
    cause = gcp_exceptions.InvalidArgument("400 invalid ranking config")
    mock_client.rank.side_effect = cause

    with patch("asyncio.sleep", new=AsyncMock()):
        with pytest.raises(RAGRerankError, match="Vertex AI rerank request failed") as exc_info:
            await reranker.rerank(
                query="bad config query",
                chunks=[_make_retrieved_chunk("chunk-1")],
                top_k=3,
            )

    assert exc_info.value.__cause__ is cause
    assert mock_client.rank.call_count == 1
