"""Unit tests for rag retrieval."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from rag.exceptions import RAGException
from rag.schemas import ParsedQuery, RetrievedChunk, RetrievedDocument, SearchQuery
from rag.search_service.retrieval import RAGRetrieval


@pytest.fixture
def mock_query_parser() -> MagicMock:
    parser = MagicMock()
    parser.parse.return_value = ParsedQuery(
        raw_text="как сбросить пароль",
        dense_text="как сбросить пароль",
        fts_terms=["сбросить", "пароль"],
        entities=[],
        top_k=5,
    )
    return parser


@pytest.fixture
def mock_embedder() -> MagicMock:
    embedder = MagicMock()
    embedder.embed_query = AsyncMock(return_value=[0.1, 0.2, 0.3])
    return embedder


@pytest.fixture
def mock_vector_search() -> AsyncMock:
    return AsyncMock(return_value=[])


@pytest.fixture
def retrieval(
    mock_query_parser: MagicMock,
    mock_embedder: MagicMock,
    mock_vector_search: AsyncMock,
) -> RAGRetrieval:
    return RAGRetrieval(
        query_parser=mock_query_parser,
        embedder=mock_embedder,
        vector_search=mock_vector_search,
    )


async def test_retrieve_returns_chunks_for_valid_query(
    retrieval: RAGRetrieval,
    mock_vector_search: AsyncMock,
) -> None:
    expected_chunks = [
        MagicMock(spec=RetrievedChunk),
        MagicMock(spec=RetrievedChunk),
    ]
    mock_vector_search.return_value = expected_chunks

    result = await retrieval.retrieve(SearchQuery(text="как сбросить пароль", top_k=5))

    assert result == expected_chunks
    mock_vector_search.assert_awaited_once()


@pytest.mark.parametrize("empty_text", ["", "   ", "\n\t"])
async def test_retrieve_raises_on_empty_query(
    retrieval: RAGRetrieval,
    mock_vector_search: AsyncMock,
    empty_text: str,
) -> None:
    with pytest.raises((ValueError, RAGException)):
        await retrieval.retrieve(SearchQuery(text=empty_text, top_k=5))

    mock_vector_search.assert_not_called()


@pytest.mark.parametrize("invalid_top_k", [0, -1, -100])
async def test_retrieve_raises_on_invalid_top_k(
    retrieval: RAGRetrieval,
    mock_vector_search: AsyncMock,
    invalid_top_k: int,
) -> None:
    with pytest.raises((ValueError, RAGException)):
        await retrieval.retrieve(SearchQuery(text="как сбросить пароль", top_k=invalid_top_k))

    mock_vector_search.assert_not_called()


async def test_retrieve_returns_empty_list_when_nothing_found(
    retrieval: RAGRetrieval,
    mock_vector_search: AsyncMock,
) -> None:
    mock_vector_search.return_value = []

    result = await retrieval.retrieve(SearchQuery(text="несуществующая фича", top_k=5))

    assert result == []
    mock_vector_search.assert_awaited_once()


async def test_retrieve_raises_on_db_connection_error(
    retrieval: RAGRetrieval,
    mock_vector_search: AsyncMock,
) -> None:
    mock_vector_search.side_effect = ConnectionError("DB connection lost")

    with pytest.raises((ConnectionError, RAGException)):
        await retrieval.retrieve(SearchQuery(text="как сбросить пароль", top_k=5))

    mock_vector_search.assert_awaited_once()
