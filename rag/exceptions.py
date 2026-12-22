"""RAG domain exceptions."""


class RAGException(Exception):
    """Base RAG exception."""


class RAGDiscoveryError(RAGException):
    """RAG file discovery exception."""


class RAGParseError(RAGException):
    """RAG parsing exception."""


class RAGSplitterError(RAGException):
    """RAG splitting exception."""


class RAGEmbeddingError(RAGException):
    """RAG embedding exception."""


class RAGRerankError(RAGException):
    """RAG reranking exception."""
