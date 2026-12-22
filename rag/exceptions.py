"""RAG exceptions"""


class RAGException(Exception):
    """Base RAG exception"""
    pass


class RAGDiscoveryError(RAGException):
    """RAG file discovery exception"""
    pass


class RAGParseError(RAGException):
    """RAG parsing exception"""
    pass


class RAGSplitterError(RAGException):
    """RAG splitting exception"""
    pass


class RAGEmbeddingError(RAGException):
    """RAG embedding exception"""
    pass


class RAGRerankError(RAGException):
    """RAG reranking exception"""
    pass
