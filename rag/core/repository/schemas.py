"""PGVector models for RAG documents"""

from datetime import datetime
from typing import List

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

try:
    from app.db import Base
except ModuleNotFoundError:
    from app.app.db import Base
try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings

JSONBCompat = JSON().with_variant(JSONB(), "postgresql")
VectorCompat = Vector(settings.RAG_EMBEDDING_DIM).with_variant(JSON(), "sqlite")
EntitiesCompat = JSON().with_variant(ARRAY(Text()), "postgresql")
TSVectorCompat = Text().with_variant(TSVECTOR(), "postgresql")


class RAGDocument(Base):
    __tablename__ = "rag_documents"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    source_path: Mapped[str] = mapped_column(Text, nullable=False)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(128), nullable=False)
    embedding_dim: Mapped[int] = mapped_column(Integer, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONBCompat, default=dict, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    chunks: Mapped[List["RAGChunk"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        UniqueConstraint("source_path", name="rag_documents_source_path_uq"),
        UniqueConstraint("checksum", name="rag_documents_checksum_uq"),
    )


class RAGChunk(Base):
    __tablename__ = "rag_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index", name="uq_rag_chunks_doc_idx"),
        Index("ix_rag_chunks_entities_gin", "entities", postgresql_using="gin"),
        Index("ix_rag_chunks_fts_vector_gin", "fts_vector", postgresql_using="gin"),
    )

    id: Mapped[str] = mapped_column(String(192), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("rag_documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    embedding: Mapped[list[float]] = mapped_column(VectorCompat, nullable=False)
    entities: Mapped[list[str]] = mapped_column(EntitiesCompat, default=list, nullable=False)
    fts_vector: Mapped[str] = mapped_column(TSVectorCompat, default="", nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSONBCompat, default=dict, nullable=False)

    document: Mapped["RAGDocument"] = relationship(back_populates="chunks")
