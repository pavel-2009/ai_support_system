"""Schemas for reranking and search results."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SearchResult(BaseModel):
    """Search result representing a retrieved and optionally reranked block or chunk."""

    document_id: str = Field(..., description="Document ID.")
    block_id: str = Field(..., description="Block ID.")
    chunk_ids: List[str] = Field(..., description="Chunk IDs.")
    text: str = Field(..., description="Result text (block or merged chunks).")
    score: float = Field(..., description="Final score.")
    retrieval_score: Optional[float] = Field(default=None, description="Retrieval score.")
    rerank_score: Optional[float] = Field(default=None, description="Rerank score.")
    is_full_block: bool = Field(..., description="Whether the text covers the full block.")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Result metadata.")


class SearchResponse(BaseModel):
    """Full search response with metadata."""

    query: str = Field(..., description="Search query.")
    results: List[SearchResult] = Field(default_factory=list, description="Search results.")
    total_candidates: int = Field(..., description="Total number of candidates before truncation.")
    reranked: bool = Field(default=False, description="Whether results were reranked.")
    expanded_blocks_count: int = Field(default=0, description="Number of expanded blocks.")
