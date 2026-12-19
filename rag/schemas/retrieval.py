"""Schemas for retrieval."""

from pydantic import BaseModel, Field

from rag.schemas import RAGChunk, RAGDocument


class RetrievedChunk(BaseModel):
    """Retrieved chunk"""
    chunk: RAGChunk = Field(..., description="Retrieved chunk")
    score: float = Field(..., description="Retrieval score")


class RetrievedDocument(BaseModel):
    """Retrieved document"""
    document: RAGDocument = Field(..., description="Retrieved document")
    score: float = Field(..., description="Retrieval score")
