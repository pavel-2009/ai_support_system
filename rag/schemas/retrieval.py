"""Schemas for retrieval."""

from pydantic import BaseModel, Field
from typing import Optional

from rag.schemas import RAGChunk, RAGDocument


class RetrievedChunk(BaseModel):
    """Retrieved chunk"""
    chunk: RAGChunk = Field(..., description="Retrieved chunk")
    score: float = Field(..., description="Retrieval score")
    retrieval_score: Optional[float] = Field(None, description="Retrieval score")
    rerank_score: Optional[float] = Field(None, description="Rerank score")


class RetrievedDocument(BaseModel):
    """Retrieved document"""
    document: RAGDocument = Field(..., description="Retrieved document")
    score: float = Field(..., description="Retrieval score")
