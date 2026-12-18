"""Entity_extractor for search service"""

import json
import pathlib


class EntityExtractor:
    """Entity extractor"""

    def __init__(self, entities_path: pathlib.Path):
        self.entities = self._load_entities(entities_path)

    def _load_entities(self, entities_path: pathlib.Path) -> dict[str, dict[str, str]]:
        """Load entities from file"""
        with open(entities_path, 'r') as f:
            return json.load(f)
