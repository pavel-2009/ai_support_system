"""Base embedder module."""

from abc import ABC, abstractmethod
from typing import List


class BaseEmbedder(ABC):
    @property
    @abstractmethod
    def dimension(self) -> int: ...

    @abstractmethod
    async def embed_texts(self, texts: List[str]) -> List[List[float]]: ...

    @abstractmethod
    async def embed_query(self, text: str) -> List[float]: ...
