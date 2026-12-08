import pathlib

from rag.indexer.discovery.toml import find_toml_files


def test_find_toml_files_excludes_eval_directories(tmp_path: pathlib.Path) -> None:
    included = tmp_path / "configs" / "settings.toml"
    excluded = tmp_path / "_eval" / "expected.toml"
    nested_excluded = tmp_path / "configs" / "_eval" / "expected.toml"

    for file_path in (included, excluded, nested_excluded):
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.touch()

    assert find_toml_files(tmp_path) == [included]
