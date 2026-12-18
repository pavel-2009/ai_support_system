"""Entity extractor shared by the RAG indexer and search service."""

import json
import pathlib
import re
from typing import Any, Dict, List

from flashtext import KeywordProcessor
import pymorphy3

try:
    from app.core.config import settings
except ModuleNotFoundError:
    from app.app.core.config import settings

_DEFAULT_ENTITIES_PATH = pathlib.Path(__file__).resolve().parents[2] / "named_entities.json"
_CYRILLIC_WORD_RE = re.compile(r"[а-яА-ЯёЁ]+")
_CYRILLIC_CHARS = "абвгдеёжзийклмнопрстуфхцчшщъыьэюяАБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"

# Live runtime tokens with random suffixes (keys, secrets, ULIDs).
_DYNAMIC_TOKEN_PATTERNS = (
    (re.compile(r"\bcp_live_[A-Za-z0-9]+\b", re.IGNORECASE), "cp_live_"),
    (re.compile(r"\bcp_test_[A-Za-z0-9]+\b", re.IGNORECASE), "cp_test_"),
    (re.compile(r"\bcp_mgmt_[A-Za-z0-9]+\b", re.IGNORECASE), "cp_mgmt_"),
    (re.compile(r"\bwhsec_[0-9a-fA-F]+\b", re.IGNORECASE), "whsec_"),
    (re.compile(r"\bws_[0-9A-Za-z]{10,}\b"), "Workspace"),
)


class EntityExtractor:
    """Extracts canonical named entities from text using dictionary + Russian lemmatization."""

    def __init__(self, entities_path: pathlib.Path | str = settings.RAG_ENTITIES_PATH) -> None:
        self._morph = pymorphy3.MorphAnalyzer()
        self._processor = KeywordProcessor(case_sensitive=False)
        for ch in _CYRILLIC_CHARS + "/@":
            self._processor.add_non_word_boundary(ch)

        self.entities = self._load_entities(pathlib.Path(entities_path))
        self._build_processor()

    @staticmethod
    def _load_entities(entities_path: pathlib.Path) -> Dict[str, Dict[str, Any]]:
        path = entities_path if entities_path.is_file() else _DEFAULT_ENTITIES_PATH
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)

    def _lemmatize(self, text: str) -> str:
        return _CYRILLIC_WORD_RE.sub(
            lambda m: self._morph.parse(m.group(0))[0].normal_form,
            text,
        )

    def _build_processor(self) -> None:
        for canonical, meta in self.entities.items():
            terms = [canonical, *meta.get("aliases", [])]
            for term in terms:
                if not term:
                    continue
                self._processor.add_keyword(term, canonical)
                lemmatized = self._lemmatize(term)
                if lemmatized != term:
                    self._processor.add_keyword(lemmatized, canonical)

    def extract_entities(self, text: str) -> List[str]:
        """Extract deduplicated canonical entity names from text."""
        if not text or not text.strip():
            return []

        found = self._processor.extract_keywords(self._lemmatize(text))
        for pattern, canonical in _DYNAMIC_TOKEN_PATTERNS:
            if pattern.search(text):
                found.append(canonical)

        return list(dict.fromkeys(found))
