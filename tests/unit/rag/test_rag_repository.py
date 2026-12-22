import hashlib
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from rag.core.repository import RAGChunk, RAGRepository
from rag.schemas import (
    EmbeddedRAGChunk,
    ParsedQuery,
    RAGBlock,
    RAGChunk as IndexerRAGChunk,
    RAGDocument as IndexerRAGDocument,
)


def _sample_parsed_query(
    top_k: int = 5,
    fts_terms: list[str] | None = None,
    entities: list[str] | None = None,
) -> ParsedQuery:
    return ParsedQuery(
        raw_text="test query",
        dense_text="test query",
        fts_terms=fts_terms or [],
        entities=entities or [],
        top_k=top_k,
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


async def test_indexer_extracts_and_persists_chunk_entities_and_fts(
    async_session: AsyncSession,
    tmp_path: Path,
) -> None:
    from rag.core.embedder.base import BaseEmbedder
    from rag.core.parsing import QueryParser
    from rag.indexer.chunking.chunker import RAGChunker
    from rag.indexer.indexer import RAGIndexer

    class _FakeEmbedder(BaseEmbedder):
        @property
        def dimension(self) -> int:
            return 768

        async def embed_texts(self, texts: list[str]) -> list[list[float]]:
            return [[0.25] + [0.0] * 767 for _ in texts]

        async def embed_query(self, text: str) -> list[float]:
            return [0.25] + [0.0] * 767

    doc_file = tmp_path / "billing.md"
    doc_file.write_text(
        "# Лимиты\nНа стартере с песочничным ключом cp_test_ действует ошибка 429 ERR_SANDBOX_DAILY_CAP.",
        encoding="utf-8",
    )

    repo = RAGRepository(async_session)
    indexer = RAGIndexer(
        rag_repository=repo,
        rag_chunker=RAGChunker(),
        rag_embedder=_FakeEmbedder(),
        rag_parser=QueryParser(),
    )

    docs_count, chunks_count = await indexer._process_batch([doc_file])
    assert (docs_count, chunks_count) == (1, 1)

    saved_doc = await repo.get_document_by_path(doc_file)
    assert saved_doc is not None

    stored_chunk = (
        await async_session.execute(
            select(RAGChunk).where(RAGChunk.document_id == saved_doc.id)
        )
    ).scalar_one()

    assert stored_chunk.entities == ["Starter", "cp_test_", "ERR_SANDBOX_DAILY_CAP"]
    assert "стартер" in stored_chunk.fts_vector
    assert "песочничный" in stored_chunk.fts_vector
    # PostgreSQL 'simple' parser splits underscore-delimited identifiers into positional lexemes
    for token in ("err", "sandbox", "daily", "cap"):
        assert f"'{token}'" in stored_chunk.fts_vector

    fts_matched = (
        await async_session.execute(
            select(RAGChunk.id).where(
                RAGChunk.id == stored_chunk.id,
                RAGChunk.fts_vector.op("@@")(func.to_tsquery("simple", "err_sandbox_daily_cap")),
            )
        )
    ).scalar_one_or_none()
    assert fts_matched == stored_chunk.id


async def test_search_returns_top_k_chunks(
    async_session: AsyncSession,
    tmp_path: Path,
) -> None:
    repo = RAGRepository(async_session)
    doc = _sample_indexer_doc(doc_id="doc-search", path=tmp_path / "search.md")
    chunks = _sample_embedded_chunks("doc-search", ["c1", "c2", "c3", "c4", "c5"])
    await repo.upsert_documents([doc], chunks)

    query_vec = [1.0] + [0.0] * 767
    results = await repo.search(_sample_parsed_query(top_k=3), query_vec)

    assert len(results) == 3


async def test_search_returns_all_when_top_k_exceeds_count(
    async_session: AsyncSession,
    tmp_path: Path,
) -> None:
    repo = RAGRepository(async_session)
    doc = _sample_indexer_doc(doc_id="doc-few", path=tmp_path / "few.md")
    chunks = _sample_embedded_chunks("doc-few", ["c1", "c2"])
    await repo.upsert_documents([doc], chunks)

    query_vec = [1.0] + [0.0] * 767
    results = await repo.search(_sample_parsed_query(top_k=10), query_vec)

    assert len(results) == 2


async def test_search_returns_empty_list_when_no_chunks(async_session: AsyncSession) -> None:
    repo = RAGRepository(async_session)
    query_vec = [1.0] + [0.0] * 767

    results = await repo.search(_sample_parsed_query(top_k=5), query_vec)

    assert results == []


@pytest.mark.parametrize("invalid_top_k", [0, -1])
async def test_search_raises_on_invalid_top_k(
    async_session: AsyncSession,
    invalid_top_k: int,
) -> None:
    repo = RAGRepository(async_session)
    query_vec = [1.0] + [0.0] * 767

    with pytest.raises(ValueError):
        await repo.search(_sample_parsed_query(top_k=invalid_top_k), query_vec)


async def test_search_raises_on_empty_embedding(async_session: AsyncSession) -> None:
    repo = RAGRepository(async_session)

    with pytest.raises(ValueError):
        await repo.search(_sample_parsed_query(top_k=5), [])


def test_build_hybrid_search_query_compiles_for_postgresql() -> None:
    from sqlalchemy.dialects import postgresql

    query = _sample_parsed_query(
        top_k=5,
        fts_terms=["ошибка", "cp_test_", "лимит"],
        entities=["Starter", "ERR_SANDBOX_DAILY_CAP"],
    )
    stmt = RAGRepository.build_hybrid_search_query(query, [0.1] * 768)
    sql = str(stmt.compile(dialect=postgresql.dialect()))

    assert "WITH dense AS" in sql
    assert "fts AS" in sql
    assert "entities AS" in sql
    assert "fused AS" in sql
    assert "to_tsquery('simple'" in sql
    assert "ts_rank_cd" in sql
    assert "&&" in sql
    assert "AS anon_1(val)" in sql
    assert "UNION ALL" in sql


def test_resolve_candidates_k_respects_min_max_and_multiplier() -> None:
    from rag.core.repository.rag_repository import _resolve_candidates_k

    # Floor by RAG_MIN_CANDIDATES (20)
    assert _resolve_candidates_k(3) == 20
    # Scaled by RAG_CANDIDATES_MULTIPLIER (10 * 4 = 40)
    assert _resolve_candidates_k(10) == 40
    # Capped by RAG_MAX_CANDIDATES (20 * 4 = 80 -> 60)
    assert _resolve_candidates_k(20) == 60
    # Never below top_k even if top_k > RAG_MAX_CANDIDATES
    assert _resolve_candidates_k(75) == 75


async def test_search_executes_hybrid_query_with_fts_and_entities(
    async_session: AsyncSession,
    tmp_path: Path,
) -> None:
    repo = RAGRepository(async_session)
    doc = _sample_indexer_doc(doc_id="doc-hybrid", path=tmp_path / "hybrid.md")
    chunks = _sample_embedded_chunks("doc-hybrid", ["alpha chunk", "beta chunk"])
    chunks[0].entities = ["Starter", "cp_test_"]
    chunks[0].fts_terms = ["стартер", "ключ"]
    chunks[1].entities = ["Enterprise"]
    chunks[1].fts_terms = ["корпоративный"]
    await repo.upsert_documents([doc], chunks)

    query = _sample_parsed_query(
        top_k=5,
        fts_terms=["стартер", "ключ"],
        entities=["Starter", "cp_test_"],
    )
    results = await repo.search(query, [1.0] + [0.0] * 767)

    assert len(results) == 2
    assert results[0].chunk.text == "alpha chunk"
