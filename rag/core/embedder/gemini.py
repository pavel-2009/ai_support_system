"""Gemini embedder for RAG."""

from google import genai
from google.genai import types
from tenacity import retry, stop_after_attempt, wait_exponential

from rag.core.embedder.base import BaseEmbedder


class GeminiEmbedder(BaseEmbedder):
    """Gemini embedder"""

    def __init__(
        self,
        api_key: str,
        model_name: str = 'gemini-embedding-001',
        dim: int = 768,
        batch_size: int = 50
    ) -> None:
        self.client = genai.Client(
            api_key=api_key
        )

        self.model_name = model_name
        self._dim = dim
        self.batch_size = batch_size
