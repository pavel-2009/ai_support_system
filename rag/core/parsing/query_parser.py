"""Entry-point text/query parser shared by RAG indexer and search service."""

import re
from typing import List, Optional, Sequence, Tuple

from rag.core.parsing.entity_extractor import EntityExtractor
from rag.core.parsing.fts_extractor import FTSExtractor
from rag.schemas.search import ParsedQuery, SearchQuery

_WHITESPACE_RE = re.compile(r"\s+")
_GREETING_PREFIX_RE = re.compile(
    r"^\s*(?:здравствуйте|привет|добр(?:ый|ое|ого)\s+(?:день|утро|вечер|времени\s+суток))[!,.:\s-]*",
    re.IGNORECASE,
)
_POLITE_PREFIX_RE = re.compile(
    r"^\s*(?:подскажите(?:\s*,?\s*пожалуйста)?|пожалуйста)[!,.:\s-]*",
    re.IGNORECASE,
)
_DENSE_MASKS = (
    (re.compile(r"\b(cp_(?:live|test|mgmt)_)([A-Za-z0-9]+)\b", re.IGNORECASE), r"\1"),
    (re.compile(r"\b(whsec_)([0-9a-fA-F]+)\b", re.IGNORECASE), r"\1"),
    (re.compile(r"\bws_[0-9A-Za-z]{10,}\b"), "ws_<ulid>"),
)


class QueryParser:
    """Extracts entities and FTS terms for queries and indexed chunks."""

    def __init__(
        self,
        entity_extractor: Optional[EntityExtractor] = None,
        fts_extractor: Optional[FTSExtractor] = None,
    ) -> None:
        self._entity_extractor = entity_extractor or EntityExtractor()
        self._fts_extractor = fts_extractor or FTSExtractor(morph=self._entity_extractor._morph)

    @staticmethod
    def _build_dense_text(raw_text: str, entities: Sequence[str]) -> str:
        cleaned = _GREETING_PREFIX_RE.sub("", raw_text)
        cleaned = _POLITE_PREFIX_RE.sub("", cleaned)
        for pattern, replacement in _DENSE_MASKS:
            cleaned = pattern.sub(replacement, cleaned)
        cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip() or raw_text.strip()

        lowered = cleaned.lower()
        missing = [entity for entity in entities if entity.lower() not in lowered]
        if missing:
            return f"{cleaned} [{', '.join(missing)}]"
        return cleaned

    def parse_chunk(self, text: str) -> Tuple[List[str], List[str]]:
        """Extract ``(entities, fts_terms)`` for a document chunk preserving term frequency."""
        entities = self._entity_extractor.extract_entities(text)
        fts_terms = self._fts_extractor.extract_terms(text, entities=entities, unique=False)
        return entities, fts_terms

    def parse(self, search_query: SearchQuery | str, top_k: int = 5) -> ParsedQuery:
        """Extract entities, FTS terms, and cleaned dense text from a search query or raw string."""
        if isinstance(search_query, str):
            raw_text = search_query
            resolved_top_k = top_k
        else:
            raw_text = search_query.text
            resolved_top_k = search_query.top_k

        entities = self._entity_extractor.extract_entities(raw_text)
        fts_terms = self._fts_extractor.extract_terms(raw_text, entities=entities, unique=True)
        dense_text = self._build_dense_text(raw_text, entities)

        return ParsedQuery(
            raw_text=raw_text,
            dense_text=dense_text,
            fts_terms=fts_terms,
            entities=entities,
            top_k=resolved_top_k,
        )
