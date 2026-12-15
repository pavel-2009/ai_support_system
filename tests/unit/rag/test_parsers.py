from pathlib import Path
import json

import pytest

from rag.exceptions import RAGParseError
from rag.indexer.parsers.json import JSONParser
from rag.indexer.parsers.jsonl import JSONLParser
from rag.indexer.parsers.md import MDParser
from rag.indexer.parsers.toml import TOMLParser
from rag.indexer.parsers.txt import TXTParser
from rag.indexer.parsers.yaml import YAMLParser


def test_yaml_parser_formats_nested_sections_cleanly(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(
        "service:\n"
        "  name: cloudpulse\n"
        "  ports:\n"
        "    - 8080\n"
        "    - 8443\n"
        "  limits:\n"
        "    rps: 100\n",
        encoding="utf-8",
    )

    doc = YAMLParser().parse(path)

    assert doc.metadata["type"] == "yaml"
    assert len(doc.blocks) == 1
    block = doc.blocks[0]
    assert block.metadata["section"] == "service"
    assert block.metadata["type"] == "yaml_section"
    assert block.text == (
        "[service]\n"
        "name: cloudpulse\n"
        "ports: 8080, 8443\n"
        "limits:\n"
        "  rps: 100"
    )


def test_yaml_parser_invalid_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("a: [1, 2", encoding="utf-8")

    with pytest.raises(RAGParseError, match="Error parsing YAML file"):
        YAMLParser().parse(path)


def test_txt_parser_splits_by_numbered_headers_with_and_without_space(tmp_path: Path) -> None:
    path = tmp_path / "runbook.txt"
    path.write_text(
        "RUNBOOK-01: SAMPLE\n\n"
        "1.FIRST SECTION\n\n"
        "Body one.\r\n\r\n\r\n"
        "2. SECOND SECTION\n\n"
        "Body two.\n",
        encoding="utf-8",
    )

    doc = TXTParser().parse(path)

    assert doc.metadata["type"] == "txt"
    assert doc.metadata["title"] == "RUNBOOK-01: SAMPLE"
    assert len(doc.blocks) == 2

    assert doc.blocks[0].metadata["section"] == "1.FIRST SECTION"
    assert doc.blocks[0].text == "RUNBOOK-01: SAMPLE\n\n1.FIRST SECTION\n\nBody one."

    assert doc.blocks[1].metadata["section"] == "2. SECOND SECTION"
    assert doc.blocks[1].text == "RUNBOOK-01: SAMPLE\n\n2. SECOND SECTION\n\nBody two."


def test_txt_parser_without_headers_returns_single_block(tmp_path: Path) -> None:
    path = tmp_path / "plain.txt"
    path.write_text("Just plain text.\n\nSecond paragraph.\n", encoding="utf-8")

    doc = TXTParser().parse(path)

    assert len(doc.blocks) == 1
    assert doc.blocks[0].metadata["section"] == "body"
    assert doc.blocks[0].text == "Just plain text.\n\nSecond paragraph."


def test_md_parser_splits_top_level_sections_and_ignores_code_comments(tmp_path: Path) -> None:
    path = tmp_path / "guide.md"
    path.write_text(
        "# Main Guide\n\n"
        "Intro paragraph.\n\n"
        "## First Section\n\n"
        "```python\n"
        "# Not a markdown header\n"
        "x = 1\n"
        "```\n\n"
        "### Subsection\n"
        "Details here.\n\n"
        "## Second Section\n\n"
        "More details.\n",
        encoding="utf-8",
    )

    doc = MDParser().parse(path)

    assert doc.metadata["type"] == "md"
    assert doc.metadata["title"] == "Main Guide"
    assert len(doc.blocks) == 3

    assert doc.blocks[0].metadata["section"] == "Main Guide"
    assert doc.blocks[0].text == "Intro paragraph."

    assert doc.blocks[1].metadata["section"] == "First Section"
    assert "# Not a markdown header" in doc.blocks[1].text
    assert "### Subsection" in doc.blocks[1].text
    assert doc.blocks[1].text.startswith("# Main Guide\n\n## First Section")

    assert doc.blocks[2].metadata["section"] == "Second Section"
    assert doc.blocks[2].text == "# Main Guide\n\n## Second Section\n\nMore details."


def test_json_parser_splits_by_entries(tmp_path: Path) -> None:
    path = tmp_path / "catalog.json"
    payload = {
        "catalog_metadata": {"catalog_id": "errors_v2", "version": "2.0.0"},
        "entries": [
            {
                "error_code": "ERR_ONE",
                "http_status": 401,
                "applies_to_plans": ["Starter", "Growth"],
                "root_causes": [
                    "First very long root cause explanation that should be formatted as a clean bullet item.",
                ],
            },
            {
                "error_code": "ERR_TWO",
                "http_status": 403,
            },
        ],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    doc = JSONParser().parse(path)

    assert doc.metadata["type"] == "json"
    assert doc.metadata["catalog_metadata"] == {"catalog_id": "errors_v2", "version": "2.0.0"}
    assert len(doc.blocks) == 2

    assert doc.blocks[0].metadata["section"] == "ERR_ONE"
    assert doc.blocks[0].metadata["entry_index"] == 0
    assert doc.blocks[0].metadata["type"] == "json_entry"
    assert doc.blocks[0].text == (
        "[ERR_ONE]\n"
        "error_code: ERR_ONE\n"
        "http_status: 401\n"
        "applies_to_plans: Starter, Growth\n"
        "root_causes:\n"
        "  - First very long root cause explanation that should be formatted as a clean bullet item."
    )
    assert doc.blocks[1].metadata["section"] == "ERR_TWO"


def test_json_parser_invalid_raises(tmp_path: Path) -> None:
    path = tmp_path / "invalid.json"
    path.write_text("{bad json", encoding="utf-8")

    with pytest.raises(RAGParseError, match="Error parsing JSON file"):
        JSONParser().parse(path)


def test_jsonl_parser_one_block_per_line(tmp_path: Path) -> None:
    path = tmp_path / "faq.jsonl"
    path.write_text(
        '{"id": "FAQ-1", "title": "First", "plans": ["Starter", "Scale"]}\n'
        "\n"
        '{"id": "FAQ-2", "title": "Second", "nested": {"k": "v"}}\n',
        encoding="utf-8",
    )

    doc = JSONLParser().parse(path)

    assert doc.metadata["type"] == "jsonl"
    assert len(doc.blocks) == 2

    assert doc.blocks[0].metadata["section"] == "FAQ-1"
    assert doc.blocks[0].metadata["line_number"] == 1
    assert doc.blocks[0].metadata["type"] == "jsonl_record"
    assert doc.blocks[0].text == "[FAQ-1]\nid: FAQ-1\ntitle: First\nplans: Starter, Scale"

    assert doc.blocks[1].metadata["section"] == "FAQ-2"
    assert doc.blocks[1].metadata["line_number"] == 2
    assert doc.blocks[1].text == "[FAQ-2]\nid: FAQ-2\ntitle: Second\nnested:\n  k: v"


def test_jsonl_parser_invalid_line_raises(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text('{"id": "ok"}\n{broken\n', encoding="utf-8")

    with pytest.raises(RAGParseError, match="line 2"):
        JSONLParser().parse(path)


def test_toml_parser_formats_nested_tables_and_arrays_of_tables(tmp_path: Path) -> None:
    path = tmp_path / "nested.toml"
    path.write_text(
        "[service]\n"
        'name = "api"\n'
        "[[service.endpoints]]\n"
        'url = "https://api.example.com"\n'
        "timeout = 5\n",
        encoding="utf-8",
    )

    doc = TOMLParser().parse(path)

    assert len(doc.blocks) == 1
    assert doc.blocks[0].text == (
        "[service]\n"
        "name: api\n"
        "endpoints:\n"
        "  - url: https://api.example.com\n"
        "    timeout: 5"
    )
