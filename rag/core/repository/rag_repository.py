"""RAG repository for indexing documents and chunks."""

import hashlib
import math
import pathlib
import re
from typing import Dict, Optional, Sequence, Tuple
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import Float, Text, cast, delete, func, literal, literal_column, select, union_all
from sqlalchemy.dialects.postgresql import ARRAY, insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings

from rag.core.repository.models import RAGChunk, RAGDocument
from rag.schemas import (
    EmbeddedRAGChunk,
    ParsedQuery,
    RAGChunk as SchemaRAGChunk,
    RAGDocument as IndexerRAGDocument,
    RetrievedChunk,
)

_TSQUERY_UNSAFE_RE = re.compile(r"[&|!():*<>'\"\\]+")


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


def _build_tsquery_string(fts_terms: Sequence[str]) -> str:
    """Sanitize normalized FTS terms and join them into an OR-based tsquery string."""
    tokens: list[str] = []
    seen: set[str] = set()
    for term in fts_terms:
        cleaned = _TSQUERY_UNSAFE_RE.sub(" ", term)
        for token in cleaned.split():
            if token and token not in seen:
                seen.add(token)
                tokens.append(token)
    return " | ".join(tokens)


def _cosine_distance(a: Sequence[float], b: Sequence[float]) -> float:
    """Compute cosine distance (1 - cosine_similarity) for SQLite fallback search."""
    if not a or not b or len(a) != len(b):
        return 1.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 1.0
    return 1.0 - (dot / (norm_a * norm_b))


def _orm_chunk_to_schema(row: RAGChunk) -> SchemaRAGChunk:
    """Convert an ORM RAGChunk row to the Pydantic RAGChunk schema."""
    metadata = dict(row.metadata_json or {})
    return SchemaRAGChunk(
        id=str(metadata.get("source_chunk_id", row.id)),
        block_id=str(metadata.get("block_id", "")),
        document_id=row.document_id,
        chunk_index=int(metadata.get("block_chunk_index", row.chunk_index)),
        text=row.content,
        metadata=metadata,
    )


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


    @staticmethod
    def build_hybrid_search_query(
        query: ParsedQuery,
        query_embedding: Sequence[float],
        *,
        candidates_k: Optional[int] = None,
        rrf_k: int = 60,
        dense_weight: float = 1.0,
        fts_weight: float = 1.0,
        entity_weight: float = 1.0,
    ) -> Select:
        """Build a PostgreSQL hybrid search query fusing dense, FTS, and entity rankings via RRF."""
        limit_k = candidates_k if candidates_k is not None else max(query.top_k * 4, 20)
        embedding_list = list(query_embedding)

        # 1. Dense vector branch (pgvector cosine distance)
        dense_distance = RAGChunk.embedding.cosine_distance(embedding_list)
        dense_cte = (
            select(
                RAGChunk.id.label("id"),
                func.row_number().over(order_by=dense_distance.asc()).label("rnk"),
            )
            .order_by(dense_distance.asc())
            .limit(limit_k)
            .cte("dense")
        )
        rrf_branches = [
            select(
                dense_cte.c.id.label("id"),
                (cast(literal(dense_weight), Float) / (literal(rrf_k) + dense_cte.c.rnk)).label("score"),
            )
        ]

        # 2. Full-text search branch (PostgreSQL tsvector + ts_rank_cd)
        tsquery_str = _build_tsquery_string(query.fts_terms)
        if tsquery_str:
            ts_query = func.to_tsquery(literal_column("'simple'"), tsquery_str)
            fts_rank_expr = func.ts_rank_cd(RAGChunk.fts_vector, ts_query)
            fts_cte = (
                select(
                    RAGChunk.id.label("id"),
                    func.row_number().over(order_by=fts_rank_expr.desc()).label("rnk"),
                )
                .where(RAGChunk.fts_vector.op("@@")(ts_query))
                .order_by(fts_rank_expr.desc())
                .limit(limit_k)
                .cte("fts")
            )
            rrf_branches.append(
                select(
                    fts_cte.c.id.label("id"),
                    (cast(literal(fts_weight), Float) / (literal(rrf_k) + fts_cte.c.rnk)).label("score"),
                )
            )

        # 3. Entity overlap branch (PostgreSQL text[] GIN index)
        unique_entities = list(dict.fromkeys(e for e in query.entities if e))
        if unique_entities:
            entities_param = cast(literal(unique_entities), ARRAY(Text()))
            entity_elem = func.unnest(RAGChunk.entities).table_valued("val")
            entity_match_count = (
                select(func.count())
                .select_from(entity_elem)
                .where(entity_elem.c.val == func.any(entities_param))
                .scalar_subquery()
            )
            entity_cte = (
                select(
                    RAGChunk.id.label("id"),
                    func.row_number().over(order_by=entity_match_count.desc()).label("rnk"),
                )
                .where(RAGChunk.entities.op("&&")(entities_param))
                .order_by(entity_match_count.desc())
                .limit(limit_k)
                .cte("entities")
            )
            rrf_branches.append(
                select(
                    entity_cte.c.id.label("id"),
                    (cast(literal(entity_weight), Float) / (literal(rrf_k) + entity_cte.c.rnk)).label("score"),
                )
            )

        # 4. Reciprocal Rank Fusion across all active branches
        unioned = union_all(*rrf_branches).subquery("rrf_parts")
        fused_cte = (
            select(
                unioned.c.id.label("id"),
                func.sum(unioned.c.score).label("score"),
            )
            .group_by(unioned.c.id)
            .cte("fused")
        )

        return (
            select(RAGChunk, fused_cte.c.score.label("score"))
            .join(fused_cte, RAGChunk.id == fused_cte.c.id)
            .order_by(fused_cte.c.score.desc())
            .limit(query.top_k)
        )

    async def _search_sqlite(
        self,
        query: ParsedQuery,
        query_embedding: Sequence[float],
        *,
        candidates_k: int,
        rrf_k: int,
        dense_weight: float,
        fts_weight: float,
        entity_weight: float,
    ) -> list[RetrievedChunk]:
        """In-memory RRF fallback for SQLite unit tests."""
        rows = (await self.session.execute(select(RAGChunk))).scalars().all()
        if not rows:
            return []

        by_id = {row.id: row for row in rows}
        scores: Dict[str, float] = {}

        # 1. Dense ranking
        dense_ranked = sorted(
            rows,
            key=lambda row: _cosine_distance(row.embedding or [], query_embedding),
        )[:candidates_k]
        for rnk, row in enumerate(dense_ranked, start=1):
            scores[row.id] = scores.get(row.id, 0.0) + dense_weight / (rrf_k + rnk)

        # 2. FTS term overlap ranking
        query_terms = {t.lower() for t in query.fts_terms if t}
        if query_terms:
            fts_scored = []
            for row in rows:
                chunk_terms = set((row.fts_vector or "").lower().split())
                overlap = len(query_terms & chunk_terms)
                if overlap > 0:
                    fts_scored.append((overlap, row.id))
            fts_scored.sort(key=lambda item: item[0], reverse=True)
            for rnk, (_, chunk_id) in enumerate(fts_scored[:candidates_k], start=1):
                scores[chunk_id] = scores.get(chunk_id, 0.0) + fts_weight / (rrf_k + rnk)

        # 3. Entity overlap ranking
        query_entities = {e for e in query.entities if e}
        if query_entities:
            entity_scored = []
            for row in rows:
                chunk_entities = set(row.entities or [])
                overlap = len(query_entities & chunk_entities)
                if overlap > 0:
                    entity_scored.append((overlap, row.id))
            entity_scored.sort(key=lambda item: item[0], reverse=True)
            for rnk, (_, chunk_id) in enumerate(entity_scored[:candidates_k], start=1):
                scores[chunk_id] = scores.get(chunk_id, 0.0) + entity_weight / (rrf_k + rnk)

        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)[: query.top_k]
        return [
            RetrievedChunk(chunk=_orm_chunk_to_schema(by_id[chunk_id]), score=score)
            for chunk_id, score in ranked
        ]

    async def search(
        self,
        query: ParsedQuery,
        query_embedding: Sequence[float],
        *,
        rrf_k: int = 60,
        dense_weight: float = 1.0,
        fts_weight: float = 1.0,
        entity_weight: float = 1.0,
    ) -> list[RetrievedChunk]:
        """Search chunks using hybrid RRF across dense embeddings, FTS vector, and entities."""
        if not query_embedding:
            raise ValueError("Query embedding cannot be empty")
        if query.top_k <= 0:
            raise ValueError("Top k must be positive")
        if rrf_k <= 0:
            raise ValueError("rrf_k must be positive")

        candidates_k = max(query.top_k * 4, 20)

        if self.session.get_bind().dialect.name == "sqlite":
            return await self._search_sqlite(
                query,
                query_embedding,
                candidates_k=candidates_k,
                rrf_k=rrf_k,
                dense_weight=dense_weight,
                fts_weight=fts_weight,
                entity_weight=entity_weight,
            )

        stmt = self.build_hybrid_search_query(
            query,
            query_embedding,
            candidates_k=candidates_k,
            rrf_k=rrf_k,
            dense_weight=dense_weight,
            fts_weight=fts_weight,
            entity_weight=entity_weight,
        )
        result = await self.session.execute(stmt)
        return [
            RetrievedChunk(chunk=_orm_chunk_to_schema(chunk), score=float(score))
            for chunk, score in result.all()
        ]
