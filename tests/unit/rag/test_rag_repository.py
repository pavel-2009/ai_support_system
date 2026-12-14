import hashlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from rag.core.repository import RAGDocument, RAGRepository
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


def _mock_session() -> AsyncMock:
    session = AsyncMock()
    session.flush = AsyncMock()
    return session


async def test_get_document_by_path_queries_normalized_posix_path() -> None:
    session = _mock_session()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    session.execute.return_value = mock_result

    repo = RAGRepository(session)
    found = await repo.get_document_by_path(Path("knowledge_base") / "guides" / "auth.md")

    assert found is None
    stmt = session.execute.await_args.args[0]
    compiled = stmt.compile(dialect=postgresql.dialect())
    assert "WHERE rag_documents.source_path =" in str(compiled)
    assert "knowledge_base/guides/auth.md" in compiled.params.values()


async def test_upsert_document_uses_config_defaults_and_pg_on_conflict(tmp_path: Path) -> None:
    file_path = tmp_path / "guide.md"
    file_path.write_text("# v1\nInitial content", encoding="utf-8")
    expected_checksum = hashlib.sha256(file_path.read_bytes()).hexdigest()

    persisted_stub = RAGDocument(
        id="uuid-v1",
        source_path=file_path.as_posix(),
        checksum=expected_checksum,
        embedding_model="gemini-embedding-2",
        embedding_dim=768,
        metadata_json={"version": 1},
    )

    session = _mock_session()
    mock_result = MagicMock()
    mock_result.scalar_one.return_value = persisted_stub
    session.execute.return_value = mock_result

    repo = RAGRepository(session)
    doc = _sample_indexer_doc(doc_id="uuid-v1", path=file_path, extra_meta={"version": 1})
    saved = await repo.upsert_document(doc)

    assert saved is persisted_stub
    session.flush.assert_awaited_once()

    stmt = session.execute.await_args.args[0]
    compiled = stmt.compile(dialect=postgresql.dialect())
    sql = str(compiled)

    assert "INSERT INTO rag_documents" in sql
    assert "ON CONFLICT (source_path) DO UPDATE" in sql
    assert "RETURNING" in sql
    assert compiled.params["embedding_model"] == "gemini-embedding-2"
    assert compiled.params["embedding_dim"] == 768
    assert compiled.params["checksum"] == expected_checksum


async def test_replace_chunks_deletes_and_inserts_in_batches() -> None:
    session = _mock_session()
    session.execute.side_effect = [
        SimpleNamespace(rowcount=3),  # DELETE result
        SimpleNamespace(rowcount=2),  # Batch 1
        SimpleNamespace(rowcount=2),  # Batch 2
        SimpleNamespace(rowcount=1),  # Batch 3
    ]

    repo = RAGRepository(session)
    chunks = _sample_embedded_chunks("doc-1", ["c0", "c1", "c2", "c3", "c4"])
    deleted, inserted = await repo.replace_chunks("doc-1", chunks, batch_size=2)

    assert (deleted, inserted) == (3, 5)
    assert session.execute.await_count == 4
    session.flush.assert_awaited_once()

    delete_stmt = session.execute.await_args_list[0].args[0]
    assert "DELETE FROM rag_chunks" in str(delete_stmt.compile(dialect=postgresql.dialect()))

    first_insert_stmt = session.execute.await_args_list[1].args[0]
    compiled_insert = first_insert_stmt.compile(dialect=postgresql.dialect())
    assert "INSERT INTO rag_chunks" in str(compiled_insert)
    assert compiled_insert.params["id_m0"] == "doc-1:0"
    assert compiled_insert.params["chunk_index_m0"] == 0
    assert compiled_insert.params["id_m1"] == "doc-1:1"
    assert compiled_insert.params["chunk_index_m1"] == 1


async def test_replace_chunks_handles_empty_sequence_and_invalid_batch_size() -> None:
    session = _mock_session()
    session.execute.return_value = SimpleNamespace(rowcount=2)

    repo = RAGRepository(session)

    with pytest.raises(ValueError, match="batch_size"):
        await repo.replace_chunks("doc-1", [], batch_size=0)

    deleted, inserted = await repo.replace_chunks("doc-1", [])
    assert (deleted, inserted) == (2, 0)
    session.execute.assert_awaited_once()
    session.flush.assert_awaited_once()
