"""YAML parser for indexer"""

import yaml
import pathlib
from typing import List
import uuid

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

        document_id: str = str(uuid.uuid4())

        blocks: List[RAGBlock] = []

        for key, value in data.items():
            block = RAGBlock(
                id=str(uuid.uuid4()),
                document_id=document_id,
                text=self._format_text(key, value),
                metadata={
                    "source": str(path),
                    "file_name": path.name,
                    "section": key,
                    "type": "yaml_section",
                }
            )

            blocks.append(block)

        return RAGDocument(
            id=document_id,
            path=path,
            blocks=blocks,
            metadata={
                "source": str(path),
                "file_name": path.name,
                "type": "yaml",
            }
        )

    def _format_text(self, key: str, value: any) -> str:
        """Format key-value pair as text"""
        if isinstance(value, dict):
            result: str = f"## {key}\n"

            for k, v in value.items():
                result += f"### {k}\n"
                result += self._format_text(k, v)

            return result

        elif isinstance(value, list):
            result: str = f"## {key}\n"

            for item in value:
                result += self._format_text(key, item)

            return result

        return f"## {key}\n{value}\n\n"
    
print(YAMLParser().parse(pathlib.Path("knowledge_base/configs/plans_matrix.yaml")))
