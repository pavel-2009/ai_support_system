"""RAG schemas."""

from pydantic import BaseModel, Field
from pathlib import Path
from typing import List, Dict, Any, Optional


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
    embedding: Optional[List[float]] = Field(None, description="Chunk embedding.")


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
    chunks: List[RAGChunk] = Field(default_factory=list, description="List of chunks.")
    metadata: Dict[str, Any] = Field(..., description="Document metadata.")
