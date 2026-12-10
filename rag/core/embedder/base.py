"""Base embedder module."""

from abc import ABC, abstractmethod
from typing import List

from rag.schemas import RAGDocument


class BaseEmbedder(ABC):
    @property
    @abstractmethod
    def dimension(self) -> int: ...

    @abstractmethod
    async def embed_documents(self, docs: List[RAGDocument]) -> List[RAGDocument]: ...

    @abstractmethod
    async def embed_query(self, text: str) -> list[float]: ...
