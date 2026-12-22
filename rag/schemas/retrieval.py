"""Schemas for retrieval."""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any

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


class SearchResult(BaseModel):
    """Search result"""
    document_id: str = Field(..., description="Document ID")
    block_id: str = Field(..., description="Block ID")
    chunk_ids: List[str] = Field(..., description="Chunk IDs")
    text: str = Field(..., description="Chunk text")
    score: float = Field(..., description="Retrieval score")
    retrieval_score: Optional[float] = Field(None, description="Retrieval score")
    rerank_score: Optional[float] = Field(None, description="Rerank score")
    is_full_block: bool = Field(..., description="Is full block")
    metadata: Dict[str, Any] = Field(..., description="Metadata")


class SearchResponse(BaseModel):
    """Search response"""
    query: str = Field(..., description="Query")
    results: List[SearchResult] = Field(..., description="Search results")
    total_candidates: int = Field(..., description="Total candidates")
    reranked: bool = Field(..., description="Reranked")
    expanded_blocks_count: int = Field(..., description="Expanded blocks count")
