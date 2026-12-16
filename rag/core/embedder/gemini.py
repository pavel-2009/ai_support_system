"""Gemini embedder for RAG."""

from typing import List

from google import genai
from google.genai import _transformers as genai_transformers
from google.genai import types
from tenacity import retry, stop_after_attempt, wait_exponential

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings

from rag.core.embedder.base import BaseEmbedder


class GeminiEmbedder(BaseEmbedder):
    """Gemini embedder."""

    MAX_BATCH_SIZE = 250

    def __init__(
        self,
        project_id: str = "project-25da66b7-efb0-4357-a5e",
        location: str = "global",
        model_name: str = settings.RAG_EMBEDDING_MODEL,
        dim: int = settings.RAG_EMBEDDING_DIM,
    ) -> None:
        self.client = genai.Client(
            vertexai=True,
            project=project_id,
            location=location,
        )
        self.model_name = model_name
        self._dim = dim

    @property
    def dimension(self) -> int:
        return self._dim

    @retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=1, max=10), reraise=True)
    async def _embed(self, texts: List[str], task_type: str) -> List[List[float]]:
        contents: List[str] | List[types.Content]
        if genai_transformers.t_is_multimodal_embedding_model(self.model_name):
            contents = [
                types.Content(parts=[types.Part.from_text(text=text)])
                for text in texts
            ]
        else:
            contents = texts

        response = await self.client.aio.models.embed_content(
            model=self.model_name,
            contents=contents,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=self._dim,
            ),
        )
        return [item.values for item in response.embeddings]

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate document embeddings, chunking requests to stay within API limits."""
        if not texts:
            return []
        embeddings: List[List[float]] = []
        for start in range(0, len(texts), self.MAX_BATCH_SIZE):
            batch = texts[start : start + self.MAX_BATCH_SIZE]
            embeddings.extend(await self._embed(batch, "RETRIEVAL_DOCUMENT"))
        return embeddings

    async def embed_query(self, text: str) -> List[float]:
        """Generate query embedding for a single search string."""
        return (await self._embed([text], "RETRIEVAL_QUERY"))[0]
