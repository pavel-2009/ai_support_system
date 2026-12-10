"""Gemini embedder for RAG."""

from google import genai
from google.genai import types
from tenacity import retry, stop_after_attempt, wait_exponential

from typing import List

from rag.core.embedder.base import BaseEmbedder


class GeminiEmbedder(BaseEmbedder):
    """Gemini embedder."""

    def __init__(
        self,
        api_key: str,
        model_name: str = 'gemini-embedding-001',
        dim: int = 768,
        batch_size: int = 50,
    ) -> None:
        self.client = genai.Client(api_key=api_key)
        self.model_name = model_name
        self._dim = dim
        self.batch_size = batch_size

    @property
    def dimension(self) -> int:
        return self._dim

    @retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, max=10), reraise=True)
    async def _embed_batch(self, texts: List[str], task_type: str) -> List[List[float]]:
        response = await self.client.aio.models.embed_content(
            model=self.model_name,
            contents=texts,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=self._dim,
            ),
        )

        return [item.values for item in response.embeddings]

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate document embeddings for a list of texts in batches."""
        if not texts:
            return []

        vectors: List[List[float]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]
            vectors.extend(await self._embed_batch(batch, 'RETRIEVAL_DOCUMENT'))

        return vectors

    async def embed_query(self, text: str) -> List[float]:
        """Generate query embedding for a single search string."""
        return (await self._embed_batch([text], 'RETRIEVAL_QUERY'))[0]
