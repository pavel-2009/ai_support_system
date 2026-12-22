"""Schemas for retrieval."""

from typing import Optional

from pydantic import BaseModel, Field

from rag.schemas.chunk import RAGChunk
from rag.schemas.document import RAGDocument


class RetrievedChunk(BaseModel):
    """Retrieved chunk."""

    chunk: RAGChunk = Field(..., description="Retrieved chunk.")
    score: float = Field(..., description="Current score (retrieval or rerank).")
    retrieval_score: Optional[float] = Field(default=None, description="Original retrieval score.")
    rerank_score: Optional[float] = Field(default=None, description="Rerank score.")


class RetrievedDocument(BaseModel):
    """Retrieved document."""

    document: RAGDocument = Field(..., description="Retrieved document.")
    score: float = Field(..., description="Retrieval score.")
