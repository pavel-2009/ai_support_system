"""RAG schemas."""

from pydantic import BaseModel, Field
from pathlib import Path
from typing import Any, Dict, List, Optional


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


class RAGBlock(BaseModel):
    """RAG block."""

    id: str = Field(..., description="Block ID.")
    document_id: str = Field(..., description="Document ID.")
    text: str = Field(..., description="Block text.")
    metadata: Dict[str, Any] = Field(..., description="Block metadata.")


class RAGDocument(BaseModel):
    """RAG document."""

    id: str = Field(..., description="Document ID.")
    path: Path = Field(..., description="Document path.")
    blocks: List[RAGBlock] = Field(..., description="List of blocks.")
    metadata: Dict[str, Any] = Field(..., description="Document metadata.")


# Search service

class SearchQuery(BaseModel):
    """Search query."""
    text: str = Field(..., description="Search query.")
    top_k: int = Field(default=5, description="Top K results.")


class ParsedQuery(BaseModel):
    """Parsed search query"""
    raw_text: str = Field(..., description="Raw search query.")
    dense_text: str = Field(..., description="Dense search query.")
    fts_terms: List[str] = Field(default_factory=list, description="FTS terms extracted from the query.")
    entities: List[str] = Field(default_factory=list, description="Entities extracted from the query.")
    top_k: int = Field(default=5, description="Top K results.")
