from pathlib import Path

import pytest

from rag.exceptions import RAGDiscoveryError
from rag.indexer.discovery.discovery import discover_files


def test_discover_files_finds_and_sorts_supported_extensions(tmp_path: Path) -> None:
    filenames = {
        "settings.toml",
        "settings.yaml",
        "legacy.yml",
        "guide.md",
        "article.html",
        "legacy.htm",
        "catalog.json",
        "records.jsonl",
        "runbook.txt",
        "table.csv",
    }

    nested = tmp_path / "nested"
    nested.mkdir(parents=True)
    for filename in filenames:
        (nested / filename).touch()
    (nested / "ignored.xml").touch()
    (nested / "ignored.bin").touch()

    found = discover_files(tmp_path)

    assert found == sorted(found)
    assert {file_path.name for file_path in found} == filenames


def test_discover_files_excludes_eval_directories_and_files(tmp_path: Path) -> None:
    included = tmp_path / "content" / "guide.md"
    excluded_dir = tmp_path / "content" / "_eval" / "case.md"
    excluded_prefixed_dir = tmp_path / "eval_set" / "case.md"
    excluded_file = tmp_path / "content" / "eval_in_kb.jsonl"

    included.parent.mkdir(parents=True)
    excluded_dir.parent.mkdir()
    excluded_prefixed_dir.parent.mkdir()

    included.touch()
    excluded_dir.touch()
    excluded_prefixed_dir.touch()
    excluded_file.touch()

    found = discover_files(tmp_path)

    assert found == [included]


def test_discover_files_returns_empty_list_for_empty_directory(tmp_path: Path) -> None:
    assert discover_files(tmp_path) == []


def test_discover_files_raises_for_missing_or_file_path(tmp_path: Path) -> None:
    with pytest.raises(RAGDiscoveryError, match="Directory not found"):
        discover_files(tmp_path / "missing")

    single_file = tmp_path / "guide.md"
    single_file.touch()
    with pytest.raises(RAGDiscoveryError, match="Path is not a directory"):
        discover_files(single_file)
