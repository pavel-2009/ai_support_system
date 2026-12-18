"""Chunk schemas for RAG indexing and embedding."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class RAGChunk(BaseModel):
    """RAG chunk."""

    id: str = Field(..., description="Chunk ID.")
    block_id: str = Field(..., description="Block ID.")
    document_id: str = Field(..., description="Document ID.")
    chunk_index: int = Field(..., description="Chunk index.")
    text: str = Field(..., description="Chunk text.")
    metadata: Dict[str, Any] = Field(..., description="Chunk metadata.")


class EmbeddedRAGChunk(BaseModel):
    """RAG chunk paired with its computed embedding vector and sparse features."""

    chunk: RAGChunk = Field(..., description="Source RAG chunk.")
    embedding: List[float] = Field(..., description="Embedding vector.")
    entities: List[str] = Field(default_factory=list, description="Canonical entities extracted from the chunk.")
    fts_terms: List[str] = Field(default_factory=list, description="Normalized FTS terms extracted from the chunk.")
    token_count: Optional[int] = Field(default=None, description="Optional token count.")
