"""Base parser class"""

from rag.schemas import RAGDocument


class RAGParser:
    def parse(self, path: str) -> RAGDocument:
        raise NotImplementedError
