"""Gemini embedder for RAG."""

from typing import List

from google import genai
from google.genai import types
from tenacity import retry, stop_after_attempt, wait_exponential

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings

from rag.core.embedder.base import BaseEmbedder


class GeminiEmbedder(BaseEmbedder):
    """Gemini embedder."""

    def __init__(
        self,
        project_id: str = "project-25da66b7-efb0-4357-a5e",
        location: str = "global",
        model_name: str = settings.RAG_EMBEDDING_MODEL,
        dim: int = settings.RAG_EMBEDDING_DIM,
        batch_size: int = settings.RAG_BATCH_SIZE,
    ) -> None:
        self.client = genai.Client(
            vertexai=True,
            project=project_id,
            location=location,
        )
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
            vectors.extend(await self._embed_batch(batch, "RETRIEVAL_DOCUMENT"))

        return vectors

    async def embed_query(self, text: str) -> List[float]:
        """Generate query embedding for a single search string."""
        return (await self._embed_batch([text], "RETRIEVAL_QUERY"))[0]