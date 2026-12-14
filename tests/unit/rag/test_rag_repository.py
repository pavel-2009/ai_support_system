import hashlib
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

try:
    from app.db import Base
except ModuleNotFoundError:
    from app.app.db import Base

from rag.core.repository import RAGChunk, RAGDocument, RAGRepository
from rag.schemas import (
    EmbeddedRAGChunk,
    RAGBlock,
    RAGChunk as IndexerRAGChunk,
    RAGDocument as IndexerRAGDocument,
)


@pytest.fixture
async def rag_session() -> AsyncSession:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(
            Base.metadata.create_all,
            tables=[RAGDocument.__table__, RAGChunk.__table__],
        )

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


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
        # Simulate multiple blocks each starting chunk_index at 0 (as RAGChunker does)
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


async def test_get_document_by_path_returns_none_when_missing(rag_session: AsyncSession) -> None:
    repo = RAGRepository(rag_session)
    found = await repo.get_document_by_path(Path("knowledge_base/missing.md"))
    assert found is None


async def test_upsert_document_inserts_and_updates_preserving_id(
    rag_session: AsyncSession,
    tmp_path: Path,
) -> None:
    repo = RAGRepository(rag_session)
    file_path = tmp_path / "guide.md"
    file_path.write_text("# v1\nInitial content", encoding="utf-8")
    expected_v1_checksum = hashlib.sha256(file_path.read_bytes()).hexdigest()

    doc_v1 = _sample_indexer_doc(doc_id="uuid-v1", path=file_path, extra_meta={"version": 1})
    saved_v1 = await repo.upsert_document(
        doc_v1,
        embedding_model="gemini-embedding-2",
        embedding_dim=768,
        status="pending",
    )

    assert saved_v1.id == "uuid-v1"
    assert saved_v1.source_path == file_path.as_posix()
    assert saved_v1.checksum == expected_v1_checksum
    assert saved_v1.embedding_model == "gemini-embedding-2"
    assert saved_v1.embedding_dim == 768
    assert saved_v1.status == "pending"
    assert saved_v1.metadata_json["version"] == 1

    # Re-parsing the modified file yields a brand-new random UUID in the parser,
    # yet upsert_document must preserve the existing primary key on source_path conflict.
    file_path.write_text("# v2\nUpdated content", encoding="utf-8")
    expected_v2_checksum = hashlib.sha256(file_path.read_bytes()).hexdigest()
    doc_v2 = _sample_indexer_doc(doc_id="uuid-v2-new", path=file_path, extra_meta={"version": 2})

    saved_v2 = await repo.upsert_document(
        doc_v2,
        embedding_model="gemini-embedding-2",
        embedding_dim=768,
        status="indexed",
    )

    assert saved_v2.id == "uuid-v1"
    assert saved_v2.checksum == expected_v2_checksum
    assert saved_v2.status == "indexed"
    assert saved_v2.metadata_json["version"] == 2

    fetched = await repo.get_document_by_path(file_path)
    assert fetched is not None
    assert fetched.id == "uuid-v1"
    assert fetched.checksum == expected_v2_checksum


async def test_replace_chunks_batches_and_replaces_existing_chunks(
    rag_session: AsyncSession,
) -> None:
    repo = RAGRepository(rag_session)
    doc = await repo.upsert_document(
        _sample_indexer_doc(doc_id="doc-chunks"),
        embedding_model="gemini-embedding-2",
        embedding_dim=768,
    )

    initial_chunks = _sample_embedded_chunks(
        doc.id,
        ["first chunk alpha", "second chunk beta", "third chunk gamma", "fourth chunk delta", "fifth"],
    )
    deleted, inserted = await repo.replace_chunks(doc.id, initial_chunks, batch_size=2)

    assert (deleted, inserted) == (0, 5)

    stored_rows = list(
        (
            await rag_session.execute(
                select(RAGChunk)
                .where(RAGChunk.document_id == doc.id)
                .order_by(RAGChunk.chunk_index.asc())
            )
        )
        .scalars()
        .all()
    )
    assert [c.chunk_index for c in stored_rows] == [0, 1, 2, 3, 4]
    assert [c.content for c in stored_rows] == [
        "first chunk alpha",
        "second chunk beta",
        "third chunk gamma",
        "fourth chunk delta",
        "fifth",
    ]
    assert stored_rows[0].token_count == 3
    assert stored_rows[1].metadata_json["block_id"] == "blk-1"
    assert stored_rows[1].metadata_json["block_chunk_index"] == 0

    # Replace with a smaller set of chunks
    updated_chunks = _sample_embedded_chunks(doc.id, ["only one", "and two"])
    deleted_2, inserted_2 = await repo.replace_chunks(doc.id, updated_chunks, batch_size=2)

    assert (deleted_2, inserted_2) == (5, 2)

    remaining = list(
        (
            await rag_session.execute(
                select(RAGChunk)
                .where(RAGChunk.document_id == doc.id)
                .order_by(RAGChunk.chunk_index.asc())
            )
        )
        .scalars()
        .all()
    )
    assert [c.content for c in remaining] == ["only one", "and two"]
    assert [c.chunk_index for c in remaining] == [0, 1]


async def test_replace_chunks_handles_empty_sequence_and_invalid_batch_size(
    rag_session: AsyncSession,
) -> None:
    repo = RAGRepository(rag_session)
    doc = await repo.upsert_document(
        _sample_indexer_doc(doc_id="doc-empty"),
        embedding_model="gemini-embedding-2",
    )
    await repo.replace_chunks(doc.id, _sample_embedded_chunks(doc.id, ["a", "b"]))

    with pytest.raises(ValueError, match="batch_size"):
        await repo.replace_chunks(doc.id, [], batch_size=0)

    deleted, inserted = await repo.replace_chunks(doc.id, [])
    assert (deleted, inserted) == (2, 0)
