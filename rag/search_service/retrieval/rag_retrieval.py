"""RAG retrieval module"""

from rag.core.parsing import QueryParser
from rag.core.embedder import BaseEmbedder, GeminiEmbedder
from rag.core.repository import RAGRepository
from rag.schemas import SearchQuery, RetrievedChunk
from typing import List


class RAGRetrieval:
    """RAG retrieval"""

    def __init__(
        self,
        query_parser: QueryParser,
        embedder: BaseEmbedder,
        repository: RAGRepository
    ) -> None:
        self.query_parser = query_parser
        self.embedder = embedder
        self.repository = repository


    def retrieve(self, query: SearchQuery) -> List[RetrievedChunk]:
        """Retrieves context-relevant chunks for a given query"""
