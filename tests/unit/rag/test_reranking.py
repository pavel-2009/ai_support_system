"""Unit tests for VertexReranker."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from rag.exceptions import RAGRerankError
from rag.schemas import RAGChunk, RetrievedChunk, SearchResponse
from rag.search_service.reranking import VertexReranker


def _chunk(chunk_id: str = "c-1", score: float = 0.03, text: str = "chunk text") -> RetrievedChunk:
    return RetrievedChunk(
        chunk=RAGChunk(
            id=chunk_id,
            block_id="b-1",
            document_id="d-1",
            chunk_index=0,
            text=text,
            metadata={"title": "Doc"},
        ),
        score=score,
    )


def _rank_response(items: list[tuple[str, float]]) -> SimpleNamespace:
    return SimpleNamespace(records=[SimpleNamespace(id=cid, score=s) for cid, s in items])


def _make_reranker(min_score: float | None = 0.25) -> tuple[VertexReranker, MagicMock]:
    with patch("rag.search_service.reranking.vertex.discoveryengine.RankServiceClient") as cls_mock:
        client = MagicMock()
        client.ranking_config_path.return_value = (
            "projects/test-project/locations/global/rankingConfigs/default_ranking_config"
        )
        cls_mock.return_value = client
        reranker = VertexReranker(project_id="test-project", min_score=min_score)
    return reranker, client


async def test_rerank_sorts_and_filters_by_min_score() -> None:
    reranker, client = _make_reranker(min_score=0.25)
    chunks = [_chunk("c-1", score=0.04), _chunk("c-2", score=0.02), _chunk("c-3", score=0.01)]
    client.rank.return_value = _rank_response([("c-1", 0.50), ("c-2", 0.90), ("c-3", 0.10)])

    res = await reranker.rerank(query="webhook error", chunks=chunks, top_k=5)

    assert isinstance(res, SearchResponse)
    assert res.reranked is True
    assert res.total_candidates == 3
    assert [r.chunk_ids for r in res.results] == [["c-2"], ["c-1"]]
    assert res.results[0].score == pytest.approx(0.90)
    assert res.results[0].retrieval_score == pytest.approx(0.02)
    assert res.results[0].rerank_score == pytest.approx(0.90)


async def test_rerank_empty_chunks_skips_api_call() -> None:
    reranker, client = _make_reranker()

    res = await reranker.rerank(query="webhook error", chunks=[], top_k=5)

    assert res.results == []
    assert res.reranked is False
    assert res.total_candidates == 0
    client.rank.assert_not_called()


@pytest.mark.parametrize("empty_query", ["", "   "])
async def test_rerank_raises_on_empty_query(empty_query: str) -> None:
    reranker, client = _make_reranker()

    with pytest.raises(ValueError):
        await reranker.rerank(query=empty_query, chunks=[_chunk()], top_k=5)

    client.rank.assert_not_called()


@pytest.mark.parametrize("bad_top_k", [0, -1])
async def test_rerank_raises_on_invalid_top_k(bad_top_k: int) -> None:
    reranker, client = _make_reranker()

    with pytest.raises(ValueError):
        await reranker.rerank(query="valid", chunks=[_chunk()], top_k=bad_top_k)

    client.rank.assert_not_called()


async def test_rerank_retries_and_raises_rag_rerank_error_on_failure() -> None:
    reranker, client = _make_reranker()
    client.rank.side_effect = RuntimeError("API unavailable")

    with patch("time.sleep"):
        with pytest.raises(RAGRerankError):
            await reranker.rerank(query="valid", chunks=[_chunk()], top_k=5)

    assert client.rank.call_count == 2
