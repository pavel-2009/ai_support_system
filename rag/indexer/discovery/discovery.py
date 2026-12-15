"""File discovery for the RAG indexer."""

import pathlib

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings
from rag.exceptions import RAGDiscoveryError
from rag.indexer.parsers.parser import PARSERS


def discover_files(path: pathlib.Path | str = settings.RAG_DATA_PATH) -> list[pathlib.Path]:
    """Collect supported RAG files under path, skipping evaluation data."""
    root = pathlib.Path(path)
    if not root.exists():
        raise RAGDiscoveryError(f"Directory not found: {root}")
    if not root.is_dir():
        raise RAGDiscoveryError(f"Path is not a directory: {root}")

    return sorted(
        file_path
        for file_path in root.rglob("*")
        if file_path.is_file()
        and file_path.suffix.lower() in PARSERS
        and not any(
            part.startswith(("_eval", "eval_"))
            for part in file_path.relative_to(root).parts
        )
    )
