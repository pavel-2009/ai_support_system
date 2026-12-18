"""Unit tests for rag retrieval."""

import pytest

from rag.schemas import ParsedQuery, RetrievedChunk, RetrievedDocument, SearchQuery
from rag.search_service.retrieval import RAGRetrieval


@pytest.fixture
def mock_vector_search():
    
