from pathlib import Path

import pytest

from rag.exceptions import RAGParseError
from rag.indexer.parsers.toml import TOMLParser


def test_parse_toml_with_root_values_and_section(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text('name = "service"\nenabled = true\n\n[database]\nhost = "localhost"\n', encoding="utf-8")

    document = TOMLParser().parse(path)

    assert document.path == path
    assert document.metadata == {
        "source": str(path),
        "file_name": "settings.toml",
        "type": "toml",
    }
    assert len(document.blocks) == 2
    root_block, section_block = document.blocks
    assert root_block.text == "[root]\nname: service\nenabled: True"
    assert root_block.metadata == {
        "source": str(path),
        "file_name": "settings.toml",
        "section": "root",
        "type": "toml_root",
    }
    assert section_block.text == "[database]\nhost: localhost"
    assert section_block.metadata == {
        "source": str(path),
        "file_name": "settings.toml",
        "section": "database",
        "type": "toml_section",
    }
    assert root_block.document_id == section_block.document_id == document.id


def test_parse_invalid_toml_raises_parse_error(tmp_path: Path) -> None:
    path = tmp_path / "invalid.toml"
    path.write_text("invalid = [", encoding="utf-8")

    with pytest.raises(RAGParseError, match="Failed to parse TOML file"):
        TOMLParser().parse(path)
