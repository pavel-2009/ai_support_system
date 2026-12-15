import hashlib
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rag.core.repository import RAGChunk, RAGRepository
from rag.schemas import (
    EmbeddedRAGChunk,
    RAGBlock,
    RAGChunk as IndexerRAGChunk,
    RAGDocument as IndexerRAGDocument,
)


def _sample_indexer_doc(
    doc_id: str = "doc-initial",
    path: Path = Path("knowledge_base/guides/auth.md"),
    body: str = "API key guide text",
    extra_meta: dict | None = None,
) -> IndexerRAGDocument:
    meta = {"source": path.as_posix(), "type": "md", **(extra_meta or {})}
    return IndexerRAGDocument(
        id=doc_id,
        path=path,
        metadata=meta,
        blocks=[
            RAGBlock(
                id="blk-1",
                document_id=doc_id,
                text=body,
                metadata={"section": "Intro"},
            )
        ],
    )


def _sample_embedded_chunks(doc_id: str, texts: list[str], dim: int = 768) -> list[EmbeddedRAGChunk]:
    items: list[EmbeddedRAGChunk] = []
    for idx, text in enumerate(texts):
        chunk = IndexerRAGChunk(
            id=f"blk-{idx}_0",
            block_id=f"blk-{idx}",
            document_id=doc_id,
            chunk_index=0,
            text=text,
            metadata={"section": f"sec-{idx}"},
        )
        vec = [float(idx + 1)] + [0.0] * (dim - 1)
        items.append(EmbeddedRAGChunk(chunk=chunk, embedding=vec, token_count=len(text.split())))
    return items


async def test_get_document_by_path_returns_none_when_missing(async_session: AsyncSession) -> None:
    repo = RAGRepository(async_session)
    found = await repo.get_document_by_path(Path("knowledge_base/missing.md"))
    assert found is None


async def test_upsert_documents_inserts_and_updates_preserving_id(
    async_session: AsyncSession,
    tmp_path: Path,
) -> None:
    repo = RAGRepository(async_session)
    file_path = tmp_path / "guide.md"
    file_path.write_text("# v1\nInitial content", encoding="utf-8")
    expected_v1_checksum = hashlib.sha256(file_path.read_bytes()).hexdigest()

    doc_v1 = _sample_indexer_doc(doc_id="uuid-v1", path=file_path, extra_meta={"version": 1})
    await repo.upsert_documents([doc_v1], [])

    saved_v1 = await repo.get_document_by_path(file_path)
    assert saved_v1 is not None
    assert saved_v1.id == "uuid-v1"
    assert saved_v1.source_path == file_path.as_posix()
    assert saved_v1.checksum == expected_v1_checksum
    assert saved_v1.embedding_model == "gemini-embedding-2"
    assert saved_v1.embedding_dim == 768
    assert saved_v1.metadata_json["version"] == 1

    # Re-parsing yields a new random UUID, but the persisted id must be preserved.
    file_path.write_text("# v2\nUpdated content", encoding="utf-8")
    expected_v2_checksum = hashlib.sha256(file_path.read_bytes()).hexdigest()
    doc_v2 = _sample_indexer_doc(doc_id="uuid-v2-new", path=file_path, extra_meta={"version": 2})
    chunks = _sample_embedded_chunks(doc_v2.id, ["chunk"])
    await repo.upsert_documents([doc_v2], chunks)

    async_session.expire_all()
    saved_v2 = await repo.get_document_by_path(file_path)
    assert saved_v2 is not None
    assert saved_v2.id == "uuid-v1"
    assert saved_v2.checksum == expected_v2_checksum
    assert saved_v2.metadata_json["version"] == 2

    stored = (await async_session.execute(select(RAGChunk))).scalars().all()
    assert [c.document_id for c in stored] == ["uuid-v1"]


async def test_upsert_documents_batch_replaces_chunks_per_document(
    async_session: AsyncSession,
    tmp_path: Path,
) -> None:
    repo = RAGRepository(async_session)
    doc_a = _sample_indexer_doc(doc_id="doc-a", path=tmp_path / "a.md", body="A body")
    doc_b = _sample_indexer_doc(doc_id="doc-b", path=tmp_path / "b.md", body="B body")

    chunks = _sample_embedded_chunks("doc-a", ["a1", "a2", "a3"]) + _sample_embedded_chunks(
        "doc-b", ["b1", "b2"]
    )
    deleted, inserted = await repo.upsert_documents([doc_a, doc_b], chunks)
    assert (deleted, inserted) == (0, 5)

    rows = (
        await async_session.execute(
            select(RAGChunk).order_by(RAGChunk.document_id, RAGChunk.chunk_index)
        )
    ).scalars().all()
    assert [(c.document_id, c.chunk_index, c.content) for c in rows] == [
        ("doc-a", 0, "a1"),
        ("doc-a", 1, "a2"),
        ("doc-a", 2, "a3"),
        ("doc-b", 0, "b1"),
        ("doc-b", 1, "b2"),
    ]
    assert rows[0].token_count == 1
    assert rows[1].metadata_json["block_id"] == "blk-1"
    assert rows[1].metadata_json["block_chunk_index"] == 0

    # Re-index: doc-a gets new chunks, doc-b gets none
    deleted_2, inserted_2 = await repo.upsert_documents(
        [doc_a, doc_b], _sample_embedded_chunks("doc-a", ["only one"])
    )
    assert (deleted_2, inserted_2) == (5, 1)

    remaining = (await async_session.execute(select(RAGChunk))).scalars().all()
    assert [(c.document_id, c.content) for c in remaining] == [("doc-a", "only one")]


async def test_upsert_documents_empty_batch_is_noop(async_session: AsyncSession) -> None:
    repo = RAGRepository(async_session)
    assert await repo.upsert_documents([], []) == (0, 0)
