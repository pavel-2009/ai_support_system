"""RAG schemas."""

from pydantic import BaseModel, Field
from pathlib import Path
from typing import Any, Dict, List, Optional


class RAGFilesFound(BaseModel):
    """RAG files found."""

    toml: List[Path] = Field(..., description="List of TOML files found.")
    yaml: List[Path] = Field(..., description="List of YAML files found.")
    md: List[Path] = Field(..., description="List of Markdown files found.")
    html: List[Path] = Field(..., description="List of HTML files found.")
    json: List[Path] = Field(..., description="List of JSON files found.")
    txt: List[Path] = Field(..., description="List of TXT files found.")
    csv: List[Path] = Field(..., description="List of CSV files found.")


class RAGChunk(BaseModel):
    """RAG chunk."""

    id: str = Field(..., description="Chunk ID.")
    block_id: str = Field(..., description="Block ID.")
    document_id: str = Field(..., description="Document ID.")
    chunk_index: int = Field(..., description="Chunk index.")
    text: str = Field(..., description="Chunk text.")
    metadata: Dict[str, Any] = Field(..., description="Chunk metadata.")


class EmbeddedRAGChunk(BaseModel):
    """RAG chunk paired with its computed embedding vector."""

    chunk: RAGChunk = Field(..., description="Source RAG chunk.")
    embedding: List[float] = Field(..., description="Embedding vector.")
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
