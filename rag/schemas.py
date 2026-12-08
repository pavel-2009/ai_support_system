"""RAG schemas."""

from pydantic import BaseModel, Field
from pathlib import Path
from typing import List


class RAGFilesFound(BaseModel):
    """RAG files found."""

    toml: List[Path] = Field(..., description="List of TOML files found.")
    yaml: List[Path] = Field(..., description="List of YAML files found.")
    md: List[Path] = Field(..., description="List of Markdown files found.")
    html: List[Path] = Field(..., description="List of HTML files found.")
    json: List[Path] = Field(..., description="List of JSON files found.")
    txt: List[Path] = Field(..., description="List of TXT files found.")
    csv: List[Path] = Field(..., description="List of CSV files found.")
