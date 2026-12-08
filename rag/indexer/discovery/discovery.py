"""TOML parser for discovery indexer."""

import os
import pathlib
import tomllib

from app.app.core.config import settings


def find_toml_files(path: pathlib.Path = settings.RAG_DATA_PATH) -> list[pathlib.Path]:
    """Find TOML files in the given path, excluding evaluation data."""
    toml_files = []
    for directory, subdirectories, filenames in os.walk(path):
        subdirectories[:] = [name for name in subdirectories if name != "_eval"]
        toml_files.extend(
            pathlib.Path(directory, filename)
            for filename in filenames
            if filename.endswith(".toml")
        )
    return toml_files
