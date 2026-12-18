"""Entity_extractor for search service"""

import json
import pathlib
from typing import List

from app.app.core.config import settings


class EntityExtractor:
    """Entity extractor"""

    def __init__(self, entities_path: pathlib.Path = settings.RAG_ENTITIES_PATHs):
        self.entities = self._load_entities(entities_path)

    def _load_entities(self, entities_path: pathlib.Path) -> dict[str, dict[str, str]]:
        """Load entities from file"""
        with open(entities_path, 'r') as f:
            return json.load(f)

    def extract_entities(self, text: str) -> List[str]:
        """Extract entities from text"""
        entities = []
        for entity in self.entities:
            if entity in text:
                entities.append(entity)
        return entities