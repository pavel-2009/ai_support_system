"""RAG repository interface and implementations"""

from uuid import uuid4
import hashlib
from abc import ABC, abstractmethod
from typing import AsyncGenerator, List, Optional, Sequence, Tuple
import pathlib

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert

from rag.core.repository.schemas import RAGChunk, RAGDocument
from rag.schemas import RAGDocument as IndexerRAGDocument, RAGChunk as IndexerRAGChunk
from app.app.core.config import settings


class RAGRepository:
    """RAG repository"""

    def get_document_by_path(self, path: pathlib.Path) -> Optional[RAGDocument]:
        """Get document by source path"""

    
    def upsert_document(self, document: IndexerRAGDocument, batch_size: int = settings.RAG_BATCH_SIZE) -> int:
        """Upsert document and return the number of inserted or updated chunks"""


    def replace_chunks(self, document_id: str, chunks: Sequence[IndexerRAGChunk]) -> Tuple[int, int]:
        """Replace chunks of document and return the number of inserted and updated chunks"""
        
        
