"""RAG repository interface and implementations"""

from uuid import uuid4
import hashlib
from abc import ABC, abstractmethod
from typing import AsyncGenerator, List, Optional, Sequence, Tuple

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert

from rag.core.repository.schemas import RAGChunk, RAGDocument


class RAGRepository:
    """RAG repository"""
