from pathlib import Path

from rag.indexer.discovery.discovery import find_rag_files, find_toml_files


def test_find_rag_files_groups_extensions_and_excludes_eval(tmp_path: Path) -> None:
    expected = {
        "toml": ["settings.toml"],
        "yaml": ["settings.yaml", "legacy.yml"],
        "md": ["guide.md"],
        "html": ["article.html"],
        "json": ["catalog.json", "records.jsonl"],
        "txt": ["runbook.txt"],
        "csv": ["table.csv"],
    }
    for filenames in expected.values():
        for filename in filenames:
            file_path = tmp_path / "nested" / filename
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.touch()

    eval_file = tmp_path / "_eval" / "excluded.json"
    eval_file.parent.mkdir()
    eval_file.touch()

    found = find_rag_files(tmp_path)

    for file_type, filenames in expected.items():
        assert set(getattr(found, file_type)) == {
            tmp_path / "nested" / filename for filename in filenames
        }
    assert set(find_toml_files(tmp_path)) == set(found.toml)
