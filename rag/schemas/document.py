"""Document and block schemas for RAG."""

from pathlib import Path
from typing import Any, Dict, List

from pydantic import BaseModel, Field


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
