"""Experimental script to verify GeminiEmbedder on sample knowledge_base chunks."""

import asyncio
import math
import os
import pathlib
import sys
from typing import List

from dotenv import load_dotenv

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from rag.core.embedder import GeminiEmbedder
from rag.indexer.chunking.chunker import RAGChunker
from rag.indexer.discovery.discovery import discover_files
from rag.indexer.parsers.parser import parse_file


def cosine_similarity(a: List[float], b: List[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


async def main() -> None:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set in environment or .env")

    query = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "What should we do if an API key is compromised?"
    )

    # Pick first chunk from up to 6 different files to keep API usage tiny
    files = discover_files()[:10]
    chunker = RAGChunker()
    sample_chunks = []
    for file_path in files:
        doc_chunks = chunker.chunk_document(parse_file(file_path))
        if doc_chunks:
            sample_chunks.append(doc_chunks[0])
        if len(sample_chunks) >= 6:
            break

    # Small batch_size=3 to exercise multi-batch splitting in embed_texts()
    embedder = GeminiEmbedder(dim=768, batch_size=30)
    print(f"Model: {embedder.model_name} | Expected dim: {embedder.dimension}")
    print(f"Embedding {len(sample_chunks)} sample chunks (batch_size={embedder.batch_size})...\n")

    texts = [chunk.text for chunk in sample_chunks]
    doc_vectors = await embedder.embed_texts(texts)

    print(f"Generated vectors: {len(doc_vectors)}")
    print(f"Vector[0] dim: {len(doc_vectors[0])}")
    print(f"Vector[0][:5]: {[round(v, 5) for v in doc_vectors[0][:5]]}\n")

    print(f"Query: {query!r}")
    query_vector = await embedder.embed_query(query)
    print(f"Query vector dim: {len(query_vector)}\n")

    ranked = sorted(
        zip(sample_chunks, doc_vectors),
        key=lambda pair: cosine_similarity(query_vector, pair[1]),
        reverse=True,
    )

    print("Top matches by cosine similarity:")
    for rank, (chunk, vec) in enumerate(ranked[:3], start=1):
        score = cosine_similarity(query_vector, vec)
        preview = chunk.text.replace("\n", " ")[:110]
        print(f"  {rank}. score={score:.4f} | doc={chunk.document_id} | {preview}...")


if __name__ == "__main__":
    asyncio.run(main())
