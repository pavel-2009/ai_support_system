"""Schemas for retrieval."""

from pydantic import BaseModel, Field

from rag.schemas.chunk import RAGChunk
from rag.schemas.document import RAGDocument


class RetrievedChunk(BaseModel):
    """Retrieved chunk."""

    chunk: RAGChunk = Field(..., description="Retrieved chunk.")
    score: float = Field(..., description="Retrieval score.")


class RetrievedDocument(BaseModel):
    """Retrieved document."""

    document: RAGDocument = Field(..., description="Retrieved document.")
    score: float = Field(..., description="Retrieval score.")
