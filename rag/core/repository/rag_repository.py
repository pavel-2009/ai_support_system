"""RAG repository for indexing documents and chunks."""

import hashlib
import pathlib
from typing import Optional, Sequence, Tuple
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings

from rag.core.repository.schemas import RAGChunk, RAGDocument
from rag.schemas import EmbeddedRAGChunk, RAGDocument as IndexerRAGDocument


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
    """Repository for persisting RAG document metadata and embedded chunks.

    Follows the Unit of Work convention: methods flush changes to the session
    without committing or rolling back transactions.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _dialect_insert(self, model):
        dialect_name = self.session.get_bind().dialect.name
        if dialect_name == "sqlite":
            return sqlite_insert(model)
        return pg_insert(model)

    async def get_document_by_path(self, path: pathlib.Path | str) -> Optional[RAGDocument]:
        """Return persisted RAGDocument by source path, or None if not indexed."""
        normalized_path = _normalize_source_path(path)
        result = await self.session.execute(
            select(RAGDocument).where(RAGDocument.source_path == normalized_path)
        )
        return result.scalar_one_or_none()

    async def upsert_document(
        self,
        document: IndexerRAGDocument,
        *,
        embedding_model: str,
        embedding_dim: int = 768,
        checksum: Optional[str] = None,
        status: str = "pending",
    ) -> RAGDocument:
        """Insert or update RAGDocument metadata by source_path without touching chunks.

        Preserves the existing document ID on conflict so foreign keys on `rag_chunks`
        stay valid across re-indexing runs.
        """
        source_path = _normalize_source_path(document.path)
        resolved_checksum = checksum or _compute_document_checksum(document)
        candidate_id = document.id or _deterministic_document_id(source_path)
        metadata_payload = dict(document.metadata)

        insert_stmt = self._dialect_insert(RAGDocument).values(
            id=candidate_id,
            source_path=source_path,
            checksum=resolved_checksum,
            embedding_model=embedding_model,
            embedding_dim=embedding_dim,
            status=status,
            metadata_json=metadata_payload,
        )

        upsert_stmt = (
            insert_stmt.on_conflict_do_update(
                index_elements=[RAGDocument.source_path],
                set_={
                    "checksum": insert_stmt.excluded.checksum,
                    "embedding_model": insert_stmt.excluded.embedding_model,
                    "embedding_dim": insert_stmt.excluded.embedding_dim,
                    "status": insert_stmt.excluded.status,
                    "metadata_json": insert_stmt.excluded.metadata_json,
                    "updated_at": func.now(),
                },
            )
            .returning(RAGDocument)
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(upsert_stmt)
        persisted_doc = result.scalar_one()
        await self.session.flush()
        return persisted_doc

    async def replace_chunks(
        self,
        document_id: str,
        chunks: Sequence[EmbeddedRAGChunk],
        *,
        batch_size: int = settings.RAG_BATCH_SIZE,
    ) -> Tuple[int, int]:
        """Atomically replace all chunks of a document with the new embedded chunks.

        Deletes existing chunks for `document_id`, inserts the new chunks in batches
        with sequential document-level `chunk_index` (`0..N-1`), and returns
        `(deleted_count, inserted_count)`.
        """
        if batch_size <= 0:
            raise ValueError("batch_size must be a positive integer")

        delete_result = await self.session.execute(
            delete(RAGChunk).where(RAGChunk.document_id == document_id)
        )
        deleted_count = int(delete_result.rowcount or 0)

        if not chunks:
            await self.session.flush()
            return deleted_count, 0

        rows = []
        for doc_chunk_idx, item in enumerate(chunks):
            source_chunk = item.chunk
            chunk_meta = {
                **source_chunk.metadata,
                "block_id": source_chunk.block_id,
                "block_chunk_index": source_chunk.chunk_index,
                "source_chunk_id": source_chunk.id,
            }
            rows.append(
                {
                    "id": _deterministic_chunk_id(document_id, doc_chunk_idx),
                    "document_id": document_id,
                    "chunk_index": doc_chunk_idx,
                    "content": source_chunk.text,
                    "token_count": item.token_count,
                    "embedding": list(item.embedding),
                    "metadata_json": chunk_meta,
                }
            )

        inserted_count = 0
        for start in range(0, len(rows), batch_size):
            batch = rows[start : start + batch_size]
            await self.session.execute(self._dialect_insert(RAGChunk), batch)
            inserted_count += len(batch)

        await self.session.flush()
        return deleted_count, inserted_count
