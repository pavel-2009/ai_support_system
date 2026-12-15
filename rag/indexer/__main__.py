"""CLI entrypoint for running the RAG indexer (`python -m rag.indexer`)."""

import asyncio

from rag.indexer import run_indexing


def main() -> None:
    asyncio.run(run_indexing())


if __name__ == "__main__":
    main()
