"""Search query schemas for RAG."""

from typing import List

from pydantic import BaseModel, Field


class SearchQuery(BaseModel):
    """Search query."""

    text: str = Field(..., description="Search query.")
    top_k: int = Field(default=5, description="Top K results.")


class ParsedQuery(BaseModel):
    """Parsed search query."""

    raw_text: str = Field(..., description="Raw search query.")
    dense_text: str = Field(..., description="Dense search query.")
    fts_terms: List[str] = Field(default_factory=list, description="FTS terms extracted from the query.")
    entities: List[str] = Field(default_factory=list, description="Entities extracted from the query.")
    top_k: int = Field(default=5, description="Top K results.")
