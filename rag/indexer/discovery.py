"""File discovery for the RAG indexer."""

import pathlib
from typing import Collection, List

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings
from rag.exceptions import RAGDiscoveryError
from rag.indexer.parsers.parser import SUPPORTED_EXTENSIONS

_EXCLUDED_PREFIXES = ("_eval", "eval_")


def discover_files(
    path: pathlib.Path | str = settings.RAG_DATA_PATH,
    supported_extensions: Collection[str] = SUPPORTED_EXTENSIONS,
) -> List[pathlib.Path]:
    """Collect supported RAG files under path, skipping evaluation directories and files."""
    root_path = pathlib.Path(path)
    if not root_path.exists():
        raise RAGDiscoveryError(f"Directory not found: {root_path}")
    if not root_path.is_dir():
        raise RAGDiscoveryError(f"Path is not a directory: {root_path}")

    normalized_extensions = {ext.lower() for ext in supported_extensions}
    files = [
        file_path
        for file_path in root_path.rglob("*")
        if file_path.is_file()
        and file_path.suffix.lower() in normalized_extensions
        and not any(
            part.startswith(_EXCLUDED_PREFIXES)
            for part in file_path.relative_to(root_path).parts
        )
    ]
    return sorted(files)
