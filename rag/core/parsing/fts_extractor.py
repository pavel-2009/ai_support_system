"""FTS terms extractor shared by the RAG indexer and search service."""

import re
from typing import List, Optional, Sequence

import pymorphy3

_TOKEN_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9_]+")
_CYRILLIC_RE = re.compile(r"[а-яА-ЯёЁ]")
_PLACEHOLDER_RE = re.compile(r"<[a-z0-9_]+>|\{[a-z0-9_]+\}")
_GREETING_RE = re.compile(
    r"\b(?:добр(?:ый|ое|ого)\s+(?:день|утро|вечер|времени\s+суток)|с\s+уважением)\b",
    re.IGNORECASE,
)

# Mask random suffixes of live keys/IDs so random hashes do not pollute FTS terms.
_DYNAMIC_MASKS = (
    (re.compile(r"\b(cp_(?:live|test|mgmt)_)([A-Za-z0-9]+)\b", re.IGNORECASE), r"\1"),
    (re.compile(r"\b(whsec_)([0-9a-fA-F]+)\b", re.IGNORECASE), r"\1"),
    (re.compile(r"\bws_[0-9A-Za-z]{10,}\b"), "workspace"),
)

# Functional Russian POS tags: prepositions, conjunctions, particles, interjections, pronouns.
_IGNORED_POS = frozenset({"PREP", "CONJ", "PRCL", "INTJ", "NPRO"})

_STOPWORDS = frozenset({
    # Russian conversational / question fillers
    "здравствуйте", "здравствовать", "привет", "пожалуйста", "спасибо", "подсказать",
    "помочь", "почему", "зачем", "как", "где", "когда", "куда", "откуда", "какой",
    "каков", "который", "чей", "сколько", "быть", "мочь", "это", "весь", "свой",
    # English basic stopwords
    "the", "and", "for", "with", "from", "that", "this", "what", "when", "where",
    "why", "how", "are", "was", "were", "have", "has", "had", "not", "can",
})


class FTSExtractor:
    """Extracts normalized lexical terms for full-text (sparse) indexing and search."""

    def __init__(self, morph: Optional[pymorphy3.MorphAnalyzer] = None) -> None:
        self._morph = morph or pymorphy3.MorphAnalyzer()

    @staticmethod
    def _sanitize(text: str) -> str:
        cleaned = _GREETING_RE.sub(" ", text)
        for pattern, replacement in _DYNAMIC_MASKS:
            cleaned = pattern.sub(replacement, cleaned)
        return cleaned

    def _normalize_token(self, token: str) -> Optional[str]:
        lowered = token.lower().replace("ё", "е")
        if len(lowered) < 2 or lowered in _STOPWORDS:
            return None

        if _CYRILLIC_RE.search(lowered):
            parsed = self._morph.parse(lowered)[0]
            if parsed.tag.POS in _IGNORED_POS:
                return None
            lemma = parsed.normal_form.replace("ё", "е")
            if len(lemma) < 2 or lemma in _STOPWORDS:
                return None
            return lemma

        return lowered

    def extract_terms(
        self,
        text: str,
        entities: Optional[Sequence[str]] = None,
        unique: bool = True,
    ) -> List[str]:
        """Extract FTS terms from text and optional canonical entities.

        Set ``unique=False`` when indexing chunks so ``to_tsvector`` preserves
        term frequencies and positional proximity.
        """
        if not text or not text.strip():
            return []

        terms: List[str] = []
        for match in _TOKEN_RE.finditer(self._sanitize(text)):
            normalized = self._normalize_token(match.group(0))
            if normalized:
                terms.append(normalized)

        if entities:
            entity_terms: List[str] = []
            for entity in entities:
                cleaned_entity = _PLACEHOLDER_RE.sub(" ", entity)
                for match in _TOKEN_RE.finditer(cleaned_entity):
                    normalized = self._normalize_token(match.group(0))
                    if normalized:
                        entity_terms.append(normalized)
            terms.extend(dict.fromkeys(entity_terms))

        if unique:
            return list(dict.fromkeys(terms))
        return terms
