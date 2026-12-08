from pathlib import Path

from rag.indexer.discovery.discovery import find_rag_files


def test_find_rag_files_groups_supported_extensions(tmp_path: Path) -> None:
    expected = {
        "toml": {"settings.toml"},
        "yaml": {"settings.yaml", "legacy.yml"},
        "md": {"guide.md"},
        "html": {"article.html"},
        "json": {"catalog.json", "records.jsonl"},
        "txt": {"runbook.txt"},
        "csv": {"table.csv"},
    }

    for filenames in expected.values():
        for filename in filenames:
            file_path = tmp_path / "nested" / filename
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.touch()
    (tmp_path / "nested" / "ignored.xml").touch()

    found = find_rag_files(tmp_path)

    for file_type, filenames in expected.items():
        assert {file_path.name for file_path in getattr(found, file_type)} == filenames


def test_find_rag_files_excludes_eval_directories(tmp_path: Path) -> None:
    included = tmp_path / "content" / "guide.md"
    excluded = tmp_path / "content" / "_eval" / "case.md"
    included.parent.mkdir(parents=True)
    excluded.parent.mkdir()
    included.touch()
    excluded.touch()

    found = find_rag_files(tmp_path)

    assert found.md == [included]


def test_find_rag_files_returns_empty_lists_for_missing_path(tmp_path: Path) -> None:
    found = find_rag_files(tmp_path / "missing")

    assert not found.toml
    assert not found.yaml
    assert not found.md
    assert not found.html
    assert not found.json
    assert not found.txt
    assert not found.csv
