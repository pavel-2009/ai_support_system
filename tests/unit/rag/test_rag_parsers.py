from pathlib import Path

import pytest

from rag.exceptions import RAGParseError
from rag.indexer.parsers import (
    CSVParser,
    HTMLParser,
    JSONLParser,
    JSONParser,
    MDParser,
    Parser,
    TOMLParser,
    TXTParser,
    YAMLParser,
    parse_file,
)


def test_md_parser_splits_sections_and_ignores_code_fence_headings(tmp_path: Path):
    file_path = tmp_path / "guide.md"
    file_path.write_text(
        "# Main Title\n\nIntro text.\n\n"
        "## First Section\n\nBody one.\n\n"
        "```bash\n# Not a heading\necho ok\n```\n\n"
        "## Second Section\n\nBody two.\n",
        encoding="utf-8",
    )

    doc = MDParser().parse(file_path)

    assert doc.metadata["type"] == "md"
    assert doc.metadata["title"] == "Main Title"
    assert [b.metadata["section"] for b in doc.blocks] == [
        "Main Title",
        "First Section",
        "Second Section",
    ]
    assert "# Not a heading" in doc.blocks[1].text
    assert doc.blocks[1].text.startswith("# Main Title\n\n## First Section")


def test_md_parser_without_headings_returns_single_body_block(tmp_path: Path):
    file_path = tmp_path / "plain.md"
    file_path.write_text("Just plain markdown text.", encoding="utf-8")

    doc = MDParser().parse(file_path)

    assert len(doc.blocks) == 1
    assert doc.blocks[0].metadata["section"] == "body"
    assert doc.blocks[0].text == "Just plain markdown text."


def test_txt_parser_splits_numbered_sections_with_title_and_intro(tmp_path: Path):
    file_path = tmp_path / "runbook.txt"
    file_path.write_text(
        "RUNBOOK-01: INCIDENT\n\n"
        "Short intro.\n\n"
        "1. CHECK LOGS\n\nLook at stderr.\n\n"
        "2. RESTART\n\nRun systemctl restart.\n",
        encoding="utf-8",
    )

    doc = TXTParser().parse(file_path)

    assert doc.metadata["type"] == "txt"
    assert doc.metadata["title"] == "RUNBOOK-01: INCIDENT"
    assert [b.metadata["section"] for b in doc.blocks] == [
        "intro",
        "1. CHECK LOGS",
        "2. RESTART",
    ]
    assert "Look at stderr." in doc.blocks[1].text


def test_json_parser_handles_entries_list_and_dict(tmp_path: Path):
    catalog_file = tmp_path / "catalog.json"
    catalog_file.write_text(
        '{"catalog_metadata": {"version": "1.0"}, "entries": [{"error_code": "ERR_A", "msg": "bad"}]}',
        encoding="utf-8",
    )
    doc = JSONParser().parse(catalog_file)
    assert doc.metadata["catalog_metadata"] == {"version": "1.0"}
    assert len(doc.blocks) == 1
    assert doc.blocks[0].metadata["section"] == "ERR_A"
    assert "[ERR_A]" in doc.blocks[0].text

    dict_file = tmp_path / "obj.json"
    dict_file.write_text('{"limits": {"rps": 100}}', encoding="utf-8")
    dict_doc = JSONParser().parse(dict_file)
    assert dict_doc.blocks[0].metadata["type"] == "json_section"
    assert dict_doc.blocks[0].metadata["section"] == "limits"


def test_json_parser_raises_on_invalid_json_or_scalar_root(tmp_path: Path):
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{broken", encoding="utf-8")
    with pytest.raises(RAGParseError):
        JSONParser().parse(bad_file)

    scalar_file = tmp_path / "scalar.json"
    scalar_file.write_text("42", encoding="utf-8")
    with pytest.raises(RAGParseError):
        JSONParser().parse(scalar_file)


def test_jsonl_parser_skips_empty_lines_and_raises_on_invalid_line(tmp_path: Path):
    file_path = tmp_path / "faq.jsonl"
    file_path.write_text(
        '{"id": "FAQ-1", "q": "How?"}\n\n{"title": "Second", "q": "Why?"}\n',
        encoding="utf-8",
    )

    doc = JSONLParser().parse(file_path)

    assert doc.metadata["type"] == "jsonl"
    assert [b.metadata["section"] for b in doc.blocks] == ["FAQ-1", "Second"]
    assert [b.metadata["line_number"] for b in doc.blocks] == [1, 2]

    bad_file = tmp_path / "bad.jsonl"
    bad_file.write_text('{"ok": 1}\n{not json}\n', encoding="utf-8")
    with pytest.raises(RAGParseError):
        JSONLParser().parse(bad_file)


def test_yaml_parser_parses_sections_and_validates_mapping(tmp_path: Path):
    file_path = tmp_path / "config.yaml"
    file_path.write_text("starter:\n  price: 49\n  tags: [a, b]\n", encoding="utf-8")

    doc = YAMLParser().parse(file_path)

    assert doc.metadata["type"] == "yaml"
    assert len(doc.blocks) == 1
    assert doc.blocks[0].metadata["section"] == "starter"
    assert "price: 49" in doc.blocks[0].text
    assert "tags: a, b" in doc.blocks[0].text

    list_yaml = tmp_path / "list.yaml"
    list_yaml.write_text("- item1\n- item2\n", encoding="utf-8")
    with pytest.raises(RAGParseError):
        YAMLParser().parse(list_yaml)


def test_toml_parser_extracts_root_scalars_and_sections(tmp_path: Path):
    file_path = tmp_path / "settings.toml"
    file_path.write_text('version = "2.0"\n\n[limits]\nrps = 100\n', encoding="utf-8")

    doc = TOMLParser().parse(file_path)

    assert doc.metadata["type"] == "toml"
    assert [b.metadata["section"] for b in doc.blocks] == ["root", "limits"]
    assert doc.blocks[0].metadata["type"] == "toml_root"
    assert "rps: 100" in doc.blocks[1].text

    bad_toml = tmp_path / "bad.toml"
    bad_toml.write_text("a = [", encoding="utf-8")
    with pytest.raises(RAGParseError):
        TOMLParser().parse(bad_toml)


def test_html_parser_strips_chrome_and_splits_sections(tmp_path: Path):
    file_path = tmp_path / "help.html"
    file_path.write_text(
        "<html><head><style>body{}</style></head><body>"
        "<header><nav>Menu</nav></header>"
        "<aside>Sidebar</aside>"
        "<article>"
        "<h1>Help Title</h1>"
        "<section id='s1'><h2>Overview</h2><p>Hello world.</p></section>"
        "<section id='s2'><h2>Limits</h2>"
        "<table><tr><th>Plan</th><th>RPS</th></tr><tr><td>Starter</td><td>100</td></tr></table>"
        "</section>"
        "</article>"
        "<footer>Footer</footer>"
        "</body></html>",
        encoding="utf-8",
    )

    doc = HTMLParser().parse(file_path)

    assert doc.metadata["type"] == "html"
    assert doc.metadata["title"] == "Help Title"
    assert [b.metadata["section"] for b in doc.blocks] == ["Overview", "Limits"]
    assert "Menu" not in doc.blocks[0].text
    assert "Sidebar" not in doc.blocks[0].text
    assert "Starter | 100" in doc.blocks[1].text


def test_csv_parser_chunks_rows_and_rejects_empty_csv(tmp_path: Path):
    file_path = tmp_path / "plans.csv"
    file_path.write_text(
        "plan, price \n"
        "Starter,49\n"
        "Growth,249\n"
        "Scale,899\n"
        "Enterprise,1999\n",
        encoding="utf-8",
    )

    doc = CSVParser().parse(file_path)

    assert doc.metadata["type"] == "csv"
    assert doc.metadata["row_count"] == 4
    assert doc.metadata["columns"] == ["plan", "price"]
    assert len(doc.blocks) == 2
    assert doc.blocks[0].metadata["row_start"] == 1
    assert doc.blocks[0].metadata["row_end"] == 3
    assert doc.blocks[1].metadata["row_start"] == 4
    assert doc.blocks[1].metadata["row_end"] == 4
    assert "plan: Starter" in doc.blocks[0].text

    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("col1,col2\n", encoding="utf-8")
    with pytest.raises(RAGParseError):
        CSVParser().parse(empty_csv)


@pytest.mark.parametrize(
    "parser_cls",
    [MDParser, TXTParser, JSONParser, JSONLParser, YAMLParser, TOMLParser, HTMLParser, CSVParser],
)
def test_parsers_raise_on_missing_file(parser_cls, tmp_path: Path):
    with pytest.raises(RAGParseError):
        parser_cls().parse(tmp_path / "missing.file")


def test_parser_discovers_and_parses_directory_excluding_eval(tmp_path: Path):
    md_file = tmp_path / "note.md"
    md_file.write_text("# Title\n\nBody.", encoding="utf-8")

    yml_file = tmp_path / "nested" / "cfg.yml"
    yml_file.parent.mkdir()
    yml_file.write_text("key: value\n", encoding="utf-8")

    eval_file = tmp_path / "_eval" / "ignored.jsonl"
    eval_file.parent.mkdir()
    eval_file.write_text('{"id": "1", "val": "ok"}\n', encoding="utf-8")

    unknown_file = tmp_path / "ignored.bin"
    unknown_file.write_text("binary", encoding="utf-8")

    docs = Parser(tmp_path).parse()
    assert sorted(doc.metadata["type"] for doc in docs) == ["md", "yaml"]

    with pytest.raises(RAGParseError):
        parse_file(unknown_file)

    with pytest.raises(RAGParseError):
        Parser(tmp_path / "nonexistent").parse()

    with pytest.raises(RAGParseError):
        Parser(md_file).parse()
