import pytest

from rag.core.parsing import EntityExtractor, FTSExtractor, QueryParser
from rag.schemas import SearchQuery


@pytest.fixture(scope="module")
def parser() -> QueryParser:
    return QueryParser()


def test_entity_extractor_handles_inflections_dynamic_tokens_and_boundaries() -> None:
    extractor = EntityExtractor()
    query = (
        "На стартере с песочничным ключом cp_test_9a8b7c6d5e4f1234 через POST /v2/events/batch "
        "в воркспейсе ws_01J9Z8K7M6N5P4Q3R2S1T0V9W8 события попали в длкью "
        "(HTTP1 administration user@email.com)"
    )

    entities = extractor.extract_entities(query)

    assert entities == [
        "Starter",
        "cp_test_",
        "POST /v2/events/batch",
        "Workspace",
        "Dead Letter Queue (DLQ)",
    ]
    assert "POST /v2/events" not in entities
    assert "P1" not in entities
    assert "admin" not in entities
    assert "Email" not in entities
    assert extractor.extract_entities("   ") == []


def test_fts_extractor_lemmatizes_masks_secrets_and_unpacks_entities() -> None:
    fts = FTSExtractor()
    query = "Добрый день! Почему с ключом cp_live_abcd123456 прилетает ошибка 429 при ротации?"

    terms = fts.extract_terms(query, entities=["cp_live_", "POST /v2/keys/{key_id}/rotate"])

    assert "добрый" not in terms
    assert "почему" not in terms
    assert "cp_live_abcd123456" not in terms
    assert "key_id" not in terms
    assert {"ключ", "cp_live_", "ошибка", "429", "ротация", "post", "v2", "keys", "rotate"}.issubset(set(terms))


def test_query_parser_parse_chunk_preserves_term_frequencies(parser: QueryParser) -> None:
    chunk_text = "Песочничный ключ на стартере: ключ ограничен лимитом 50 RPS."

    entities, fts_terms = parser.parse_chunk(chunk_text)

    assert entities == ["cp_test_", "Starter"]
    assert fts_terms.count("ключ") == 2
    assert "cp_test_" in fts_terms
    assert "starter" in fts_terms


def test_query_parser_supports_search_query_and_raw_string(parser: QueryParser) -> None:
    raw = (
        "Добрый день! Подскажите, пожалуйста, почему с песочничным ключом cp_test_9a8b7c6d5e4f "
        "не работает капа расходов на стартере?"
    )

    parsed_from_model = parser.parse(SearchQuery(text=raw, top_k=3))
    parsed_from_str = parser.parse(raw)

    assert parsed_from_model.top_k == 3
    assert parsed_from_str.top_k == 5
    assert parsed_from_model.raw_text == raw
    assert parsed_from_model.entities == ["cp_test_", "spending_cap_usd", "Starter"]
    assert "cp_test_9a8b7c6d5e4f" not in parsed_from_model.dense_text
    assert parsed_from_model.dense_text.endswith("[spending_cap_usd, Starter]")
    assert "spending_cap_usd" in parsed_from_model.fts_terms


def test_query_parser_does_not_duplicate_entities_already_present_in_text(parser: QueryParser) -> None:
    query = "Ошибка 422 ERR_BATCH_COUNT_EXCEEDED на POST /v2/events/batch"

    parsed = parser.parse(query)

    assert parsed.entities == ["ERR_BATCH_COUNT_EXCEEDED", "POST /v2/events/batch"]
    assert parsed.dense_text == query
