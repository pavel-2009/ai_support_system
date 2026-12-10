"""Embedders."""

from rag.core.embedder.base import BaseEmbedder
from rag.core.embedder.gemini import GeminiEmbedder

__all__ = ['BaseEmbedder', 'GeminiEmbedder']
