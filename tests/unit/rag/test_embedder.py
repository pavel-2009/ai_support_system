from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from rag.core.embedder import GeminiEmbedder


def _make_response(vectors: list[list[float]]) -> SimpleNamespace:
    return SimpleNamespace(
        embeddings=[SimpleNamespace(values=vec) for vec in vectors]
    )


def _build_embedder(dim: int = 768, batch_size: int = 2) -> tuple[GeminiEmbedder, AsyncMock]:
    with patch("rag.core.embedder.gemini.genai.Client") as mock_client_cls:
        embed_content_mock = AsyncMock()
        mock_client = MagicMock()
        mock_client.aio.models.embed_content = embed_content_mock
        mock_client_cls.return_value = mock_client

        embedder = GeminiEmbedder(
            project_id="test-project",
            location="global",
            model_name="gemini-embedding-001",
            dim=dim,
            batch_size=batch_size,
        )
    return embedder, embed_content_mock


def test_dimension_property_returns_configured_dim() -> None:
    embedder, _ = _build_embedder(dim=512)
    assert embedder.dimension == 512


async def test_embed_texts_empty_input_skips_api_call() -> None:
    embedder, embed_content_mock = _build_embedder()

    result = await embedder.embed_texts([])

    assert result == []
    embed_content_mock.assert_not_called()


async def test_embed_texts_batches_requests_and_preserves_order() -> None:
    embedder, embed_content_mock = _build_embedder(dim=3, batch_size=2)
    embed_content_mock.side_effect = [
        _make_response([[1.0, 0.0, 0.0], [2.0, 0.0, 0.0]]),
        _make_response([[3.0, 0.0, 0.0], [4.0, 0.0, 0.0]]),
        _make_response([[5.0, 0.0, 0.0]]),
    ]

    texts = ["t1", "t2", "t3", "t4", "t5"]
    vectors = await embedder.embed_texts(texts)

    assert vectors == [
        [1.0, 0.0, 0.0],
        [2.0, 0.0, 0.0],
        [3.0, 0.0, 0.0],
        [4.0, 0.0, 0.0],
        [5.0, 0.0, 0.0],
    ]
    assert embed_content_mock.await_count == 3

    batches_sent = [call.kwargs["contents"] for call in embed_content_mock.await_args_list]
    assert batches_sent == [["t1", "t2"], ["t3", "t4"], ["t5"]]

    first_call_kwargs = embed_content_mock.await_args_list[0].kwargs
    assert first_call_kwargs["model"] == "gemini-embedding-001"
    assert first_call_kwargs["config"].task_type == "RETRIEVAL_DOCUMENT"
    assert first_call_kwargs["config"].output_dimensionality == 3


async def test_embed_query_uses_retrieval_query_task_type() -> None:
    embedder, embed_content_mock = _build_embedder(dim=4)
    embed_content_mock.return_value = _make_response([[0.1, 0.2, 0.3, 0.4]])

    vector = await embedder.embed_query("how to reset api key")

    assert vector == [0.1, 0.2, 0.3, 0.4]
    embed_content_mock.assert_awaited_once()
    kwargs = embed_content_mock.await_args.kwargs
    assert kwargs["contents"] == ["how to reset api key"]
    assert kwargs["config"].task_type == "RETRIEVAL_QUERY"
    assert kwargs["config"].output_dimensionality == 4


async def test_embed_texts_retries_on_transient_failure() -> None:
    embedder, embed_content_mock = _build_embedder(dim=2, batch_size=10)
    embed_content_mock.side_effect = [
        RuntimeError("429 Too Many Requests"),
        RuntimeError("503 Unavailable"),
        _make_response([[0.5, 0.5]]),
    ]

    with patch("asyncio.sleep", new=AsyncMock()):
        vectors = await embedder.embed_texts(["retry me"])

    assert vectors == [[0.5, 0.5]]
    assert embed_content_mock.await_count == 3


async def test_embed_texts_reraises_after_max_retries() -> None:
    embedder, embed_content_mock = _build_embedder(dim=2, batch_size=10)
    embed_content_mock.side_effect = RuntimeError("persistent error")

    with patch("asyncio.sleep", new=AsyncMock()):
        with pytest.raises(RuntimeError, match="persistent error"):
            await embedder.embed_texts(["fail"])

    assert embed_content_mock.await_count == 4
