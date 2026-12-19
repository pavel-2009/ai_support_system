"""RAG repository for indexing documents and chunks."""

import hashlib
import pathlib
from typing import Dict, Optional, Sequence, Tuple
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import delete, func, literal_column, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings

from rag.core.repository.models import RAGChunk, RAGDocument
from rag.schemas import EmbeddedRAGChunk, RetrievedChunk, RAGDocument as IndexerRAGDocument


def _normalize_source_path(path: pathlib.Path | str) -> str:
    """Normalize source path to deterministic POSIX format."""
    return pathlib.Path(path).as_posix()


def _compute_document_checksum(document: IndexerRAGDocument) -> str:
    """Compute SHA-256 checksum from raw file bytes, falling back to parsed blocks."""
    file_path = pathlib.Path(document.path)
    if file_path.is_file():
        return hashlib.sha256(file_path.read_bytes()).hexdigest()

    hasher = hashlib.sha256()
    for block in document.blocks:
        hasher.update(block.text.encode("utf-8"))
        hasher.update(b"\0")
    return hasher.hexdigest()


def _deterministic_document_id(source_path: str) -> str:
    """Generate a stable document ID from the normalized source path."""
    return str(uuid5(NAMESPACE_URL, f"rag-doc:{source_path}"))


def _deterministic_chunk_id(document_id: str, doc_chunk_index: int) -> str:
    """Generate a stable chunk primary key unique per (document_id, chunk_index)."""
    return f"{document_id}:{doc_chunk_index}"


class RAGRepository:
    """Repository for persisting RAG document metadata and embedded chunks."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _dialect_insert(self, model):
        if self.session.get_bind().dialect.name == "sqlite":
            return sqlite_insert(model)
        return pg_insert(model)

    async def get_document_by_path(self, path: pathlib.Path | str) -> Optional[RAGDocument]:
        """Return persisted RAGDocument by source path, or None if not indexed."""
        normalized_path = _normalize_source_path(path)
        result = await self.session.execute(
            select(RAGDocument).where(RAGDocument.source_path == normalized_path)
        )
        return result.scalar_one_or_none()

    async def upsert_documents(
        self,
        documents: Sequence[IndexerRAGDocument],
        chunks: Sequence[EmbeddedRAGChunk],
        embedding_model: str = settings.RAG_EMBEDDING_MODEL,
        embedding_dim: int = settings.RAG_EMBEDDING_DIM,
    ) -> Tuple[int, int]:
        """Upsert a batch of documents and replace all their chunks.

        One statement for documents upsert, one for deleting old chunks and
        one for inserting new chunks. Returns (deleted_chunks, inserted_chunks).
        """
        if not documents:
            return 0, 0

        # 1. Upsert documents metadata
        doc_rows = []
        for document in documents:
            source_path = _normalize_source_path(document.path)
            doc_rows.append(
                {
                    "id": document.id or _deterministic_document_id(source_path),
                    "source_path": source_path,
                    "checksum": _compute_document_checksum(document),
                    "embedding_model": embedding_model,
                    "embedding_dim": embedding_dim,
                    "metadata_json": dict(document.metadata),
                }
            )

        insert_stmt = self._dialect_insert(RAGDocument).values(doc_rows)
        result = await self.session.execute(
            insert_stmt.on_conflict_do_update(
                index_elements=[RAGDocument.source_path],
                set_={
                    "checksum": insert_stmt.excluded.checksum,
                    "embedding_model": insert_stmt.excluded.embedding_model,
                    "embedding_dim": insert_stmt.excluded.embedding_dim,
                    "metadata_json": insert_stmt.excluded.metadata_json,
                    "updated_at": func.now(),
                },
            ).returning(RAGDocument.id, RAGDocument.source_path)
        )

        # Existing documents keep their persisted id, so map parser id -> persisted id
        persisted_ids = {row.source_path: row.id for row in result}
        doc_id_map = {
            document.id: persisted_ids[_normalize_source_path(document.path)]
            for document in documents
        }

        # 2. Delete old chunks of all documents in the batch
        delete_result = await self.session.execute(
            delete(RAGChunk).where(RAGChunk.document_id.in_(doc_id_map.values()))
        )
        deleted_count = int(delete_result.rowcount or 0)

        if not chunks:
            await self.session.flush()
            return deleted_count, 0

        # 3. Insert new chunks
        is_sqlite = self.session.get_bind().dialect.name == "sqlite"
        rows = []
        doc_chunk_counters: Dict[str, int] = {}
        for item in chunks:
            source_chunk = item.chunk
            document_id = doc_id_map[source_chunk.document_id]
            doc_chunk_idx = doc_chunk_counters.get(document_id, 0)
            doc_chunk_counters[document_id] = doc_chunk_idx + 1
            fts_text = " ".join(item.fts_terms)

            rows.append(
                {
                    "id": _deterministic_chunk_id(document_id, doc_chunk_idx),
                    "document_id": document_id,
                    "chunk_index": doc_chunk_idx,
                    "content": source_chunk.text,
                    "token_count": item.token_count,
                    "embedding": list(item.embedding),
                    "entities": list(item.entities),
                    "fts_vector": (
                        fts_text
                        if is_sqlite
                        else func.to_tsvector(literal_column("'simple'"), fts_text)
                    ),
                    "metadata_json": {
                        **source_chunk.metadata,
                        "block_id": source_chunk.block_id,
                        "block_chunk_index": source_chunk.chunk_index,
                        "source_chunk_id": source_chunk.id,
                    },
                }
            )

        await self.session.execute(self._dialect_insert(RAGChunk).values(rows))
        await self.session.flush()
        return deleted_count, len(rows)


    async def search(self, query_embedding: list[float], top_k: int) -> list[RetrievedChunk]:
        """Search similar vectors using hybrid search"""
        if not query_embedding:
            raise ValueError("Query embedding cannot be empty")
        if top_k <= 0:
            raise ValueError("Top k must be positive")
        
        
