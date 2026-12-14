from logging.config import fileConfig
import asyncio
from pathlib import Path
import sys

from alembic import context
from alembic.operations import ops
from pgvector.sqlalchemy import Vector
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if (PROJECT_ROOT / "rag").is_dir() and str(PROJECT_ROOT) not in sys.path:
    sys.path.append(str(PROJECT_ROOT))

from app.core.config import settings
from app.db import Base
from app.models.user import User, UserRole  # noqa: F401
from app.models.message import Message  # noqa: F401
from app.models.conversation import (  # noqa: F401
    AuditLog,
    Channel,
    Conversation,
    ConversationOperatorLink,
    Priority,
    Status,
)
from rag.core.repository.schemas import RAGChunk, RAGDocument  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _is_vector_type(col_type) -> bool:
    """Return True if column type (or its dialect variant) is a pgvector Vector."""
    if isinstance(col_type, Vector):
        return True
    mapping = getattr(col_type, "_variant_mapping", None)
    if mapping:
        return any(isinstance(v, Vector) for v in mapping.values())
    impl = getattr(col_type, "impl", None)
    return isinstance(impl, Vector)


def render_item(type_, obj, autogen_context):
    """Add pgvector import when Vector columns are rendered."""
    if type_ == "type" and _is_vector_type(obj):
        autogen_context.imports.add("import pgvector.sqlalchemy")
    return False


def _ops_contain_vector(op_list) -> bool:
    """Check recursively whether migration operations use a pgvector Vector column."""
    for operation in op_list:
        if isinstance(operation, ops.CreateTableOp):
            for col in operation.columns:
                if hasattr(col, "type") and _is_vector_type(col.type):
                    return True
        elif isinstance(operation, ops.AddColumnOp):
            col = operation.column
            if hasattr(col, "type") and _is_vector_type(col.type):
                return True
        elif hasattr(operation, "ops") and _ops_contain_vector(operation.ops):
            return True
    return False


def process_revision_directives(context, revision, directives):
    """Ensure pgvector extension is enabled before creating Vector columns."""
    if not getattr(context.config.cmd_opts, "autogenerate", False) or not directives:
        return
    script = directives[0]
    if script.upgrade_ops and _ops_contain_vector(script.upgrade_ops.ops):
        script.upgrade_ops.ops.insert(
            0,
            ops.ExecuteSQLOp("CREATE EXTENSION IF NOT EXISTS vector"),
        )


def run_migrations_offline() -> None:
    """Run migrations in offline mode."""
    context.configure(
        url=settings.DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_item=render_item,
        process_revision_directives=process_revision_directives,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    """Configure Alembic and run migrations on a synchronous connection."""
    render_as_batch = connection.dialect.name == "sqlite"

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=render_as_batch,
        render_item=render_item,
        process_revision_directives=process_revision_directives,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations using the configured async database URL."""
    connectable = create_async_engine(
        settings.DATABASE_URL,
        poolclass=pool.NullPool,
    )

    try:
        async with connectable.connect() as connection:
            await connection.run_sync(do_run_migrations)
    finally:
        await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
