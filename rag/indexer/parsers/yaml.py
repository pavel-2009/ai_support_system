"""YAML parser for indexer"""

import yaml
import pathlib

from rag.indexer.parsers.base import RAGParser
from rag.schemas import RAGBlock, RAGDocument
from rag.exceptions import RAGParseError


class YAMLParser(RAGParser):
    """YAML parser"""

    def parse(self, path: pathlib.Path) -> RAGDocument:
        """Parse YAML file and return RAGDocument"""

        try:
            with open(path, encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except yaml.YAMLError as exc:
            raise RAGParseError(f"Error parsing YAML file {path}: {exc}")
        except Exception as e:
            raise RAGParseError(f"Unexpected error parsing YAML file {path}: {str(e)}")

        return data

print(YAMLParser().parse(pathlib.Path("knowledge_base/configs/plans_matrix.yaml")))