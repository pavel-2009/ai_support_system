"""File discovery for the RAG indexer."""

import os
import pathlib
import tomllib

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings
from rag.schemas import RAGFilesFound


def find_rag_files(path: pathlib.Path = settings.RAG_DATA_PATH) -> RAGFilesFound:
    """Find supported RAG files, excluding evaluation data."""
    files_by_type: dict[str, list[pathlib.Path]] = {
        "toml": [],
        "yaml": [],
        "md": [],
        "html": [],
        "json": [],
        "txt": [],
        "csv": [],
    }
    extension_to_type = {
        ".toml": "toml",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".md": "md",
        ".html": "html",
        ".json": "json",
        ".jsonl": "json",
        ".txt": "txt",
        ".csv": "csv",
    }

    for directory, subdirectories, filenames in os.walk(path):
        subdirectories[:] = [name for name in subdirectories if name != "_eval"]
        for filename in filenames:
            file_type = extension_to_type.get(pathlib.Path(filename).suffix.lower())
            if file_type is not None:
                files_by_type[file_type].append(pathlib.Path(directory, filename))

    return RAGFilesFound(**files_by_type)
