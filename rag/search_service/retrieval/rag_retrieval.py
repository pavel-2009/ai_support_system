"""RAG retrieval module"""

from rag.core.parsing import QueryParser
from rag.core.embedder import BaseEmbedder, GeminiEmbedder
from app.app.db import init_vector_store, vector_store


class RAGRetrieval:
    """RAG retrieval"""

    def __init__(
        self,
        query_parser: QueryParser,
        embedder: BaseEmbedder,
        vector_search: 
    )
