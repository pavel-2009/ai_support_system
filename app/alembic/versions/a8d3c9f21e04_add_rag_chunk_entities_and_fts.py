"""add_rag_chunk_entities_and_fts

Revision ID: a8d3c9f21e04
Revises: f1b4b88c09b0
Create Date: 2026-12-18 15:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a8d3c9f21e04"
down_revision: Union[str, Sequence[str], None] = "f1b4b88c09b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add canonical entities array and FTS tsvector columns with GIN indexes to rag_chunks."""
    op.add_column(
        "rag_chunks",
        sa.Column(
            "entities",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
    )
    op.add_column(
        "rag_chunks",
        sa.Column(
            "fts_vector",
            postgresql.TSVECTOR(),
            server_default=sa.text("''::tsvector"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_rag_chunks_entities_gin",
        "rag_chunks",
        ["entities"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_rag_chunks_fts_vector_gin",
        "rag_chunks",
        ["fts_vector"],
        unique=False,
        postgresql_using="gin",
    )


def downgrade() -> None:
    """Remove entities and fts_vector columns and their indexes from rag_chunks."""
    op.drop_index("ix_rag_chunks_fts_vector_gin", table_name="rag_chunks")
    op.drop_index("ix_rag_chunks_entities_gin", table_name="rag_chunks")
    op.drop_column("rag_chunks", "fts_vector")
    op.drop_column("rag_chunks", "entities")
