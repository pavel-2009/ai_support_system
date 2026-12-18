"""RAG chunking utilities."""

from langchain_text_splitters import RecursiveCharacterTextSplitter

from typing import List

from rag.schemas.chunk import RAGChunk
from rag.schemas.document import RAGDocument


class RAGChunker:
    """RAG chunker."""

    def __init__(self, chunk_size: int = 1300, chunk_overlap: int = 200):
        """Initialize RAG chunker."""
        self.text_splitter = RecursiveCharacterTextSplitter(separators=["\n\n", "\n", ".", " "],)


    def chunk_document(self, doc: RAGDocument) -> List[RAGChunk]:
        """Splitting doc into several chunks of 1300 size with 15% overlap"""

        chunks: List[RAGChunk] = []

        for block in doc.blocks:
            base_meta = {**doc.metadata, **block.metadata}
            text = block.text.strip()

            if not text:
                continue

            parts = self.text_splitter.split_text(text)

            if len(parts) <= 1:
                chunks.append(
                    RAGChunk(
                        id=f"{doc.id}_{block.id}_0",
                        document_id=doc.id,
                        block_id=block.id,
                        chunk_index=0,
                        text=text,
                        metadata=base_meta,
                    )
                )
                continue

            header = base_meta.get('title', '') or base_meta.get('section', '')
            total = len(parts)

            for idx, part in enumerate(parts):
                chunk_text = part.strip()
                if idx > 0 and header and not chunk_text.startswith(header):
                    chunk_text = f"{header}\n{chunk_text}"

                chunks.append(
                    RAGChunk(
                        id=f"{block.id}:{idx}",
                        document_id=doc.id,
                        block_id=block.id,
                        chunk_index=idx,
                        text=chunk_text,
                        metadata={**base_meta, "chunk_index": idx, "total_chunks": total},
                    )
                )

        return chunks

    def chunk_documents(self, docs: List[RAGDocument]) -> List[RAGChunk]:
        """Splitting many docs into chunks"""
        return [chunk for doc in docs for chunk in self.chunk_document(doc)]
