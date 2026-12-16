from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from rag.core.embedder import GeminiEmbedder


def _make_response(vectors: list[list[float]]) -> SimpleNamespace:
    return SimpleNamespace(
        embeddings=[SimpleNamespace(values=vec) for vec in vectors]
    )


def _build_embedder(dim: int = 768) -> tuple[GeminiEmbedder, AsyncMock]:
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


async def test_embed_texts_sends_all_texts_in_single_call() -> None:
    embedder, embed_content_mock = _build_embedder(dim=3)
    embed_content_mock.return_value = _make_response(
        [[1.0, 0.0, 0.0], [2.0, 0.0, 0.0], [3.0, 0.0, 0.0]]
    )

    vectors = await embedder.embed_texts(["t1", "t2", "t3"])

    assert vectors == [[1.0, 0.0, 0.0], [2.0, 0.0, 0.0], [3.0, 0.0, 0.0]]
    embed_content_mock.assert_awaited_once()
    kwargs = embed_content_mock.await_args.kwargs
    assert kwargs["contents"] == ["t1", "t2", "t3"]
    assert kwargs["model"] == "gemini-embedding-001"
    assert kwargs["config"].task_type == "RETRIEVAL_DOCUMENT"
    assert kwargs["config"].output_dimensionality == 3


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
    embedder, embed_content_mock = _build_embedder(dim=2)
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
    embedder, embed_content_mock = _build_embedder(dim=2)
    embed_content_mock.side_effect = RuntimeError("persistent error")

    with patch("asyncio.sleep", new=AsyncMock()):
        with pytest.raises(RuntimeError, match="persistent error"):
            await embedder.embed_texts(["fail"])

    assert embed_content_mock.await_count == 4


async def test_embed_texts_wraps_each_text_as_content_for_gemini_embedding_2() -> None:
    with patch("rag.core.embedder.gemini.genai.Client") as mock_client_cls:
        embed_content_mock = AsyncMock(
            return_value=_make_response([[1.0, 0.0], [0.0, 1.0]])
        )
        mock_client = MagicMock()
        mock_client.aio.models.embed_content = embed_content_mock
        mock_client_cls.return_value = mock_client

        embedder = GeminiEmbedder(
            project_id="test-project",
            location="global",
            model_name="gemini-embedding-2",
            dim=2,
        )

    vectors = await embedder.embed_texts(["t1", "t2"])

    assert vectors == [[1.0, 0.0], [0.0, 1.0]]
    contents = embed_content_mock.await_args.kwargs["contents"]
    assert len(contents) == 2
    assert all(len(c.parts) == 1 and c.parts[0].text == t for c, t in zip(contents, ["t1", "t2"]))


async def test_embed_texts_splits_requests_exceeding_max_batch_size() -> None:
    embedder, embed_content_mock = _build_embedder(dim=1)
    embed_content_mock.side_effect = [
        _make_response([[float(i)] for i in range(250)]),
        _make_response([[float(i)] for i in range(250, 260)]),
    ]

    texts = [f"t{i}" for i in range(260)]
    vectors = await embedder.embed_texts(texts)

    assert len(vectors) == 260
    assert vectors[0] == [0.0]
    assert vectors[259] == [259.0]
    assert embed_content_mock.await_count == 2
    assert len(embed_content_mock.await_args_list[0].kwargs["contents"]) == 250
    assert len(embed_content_mock.await_args_list[1].kwargs["contents"]) == 10
