from pathlib import Path

from rag.indexer.chunking.chunker import RAGChunker
from rag.schemas import RAGBlock, RAGDocument


def test_chunk_document_single_chunk_and_skips_empty_blocks() -> None:
    doc = RAGDocument(
        id="doc-1",
        path=Path("guide.md"),
        metadata={"source": "guide.md", "type": "md"},
        blocks=[
            RAGBlock(
                id="blk-empty",
                document_id="doc-1",
                text="   \n\t  ",
                metadata={"section": "Empty"},
            ),
            RAGBlock(
                id="blk-1",
                document_id="doc-1",
                text="  Short block body.  ",
                metadata={"section": "Intro"},
            ),
        ],
    )

    chunks = RAGChunker().chunk_document(doc)

    assert len(chunks) == 1
    assert chunks[0].id == "doc-1_blk-1_0"
    assert chunks[0].document_id == "doc-1"
    assert chunks[0].block_id == "blk-1"
    assert chunks[0].chunk_index == 0
    assert chunks[0].text == "Short block body."
    assert chunks[0].metadata == {
        "source": "guide.md",
        "type": "md",
        "section": "Intro",
    }


def test_chunk_document_splits_long_block_and_prepends_header() -> None:
    paragraph = " ".join(["word"] * 200)
    long_text = "\n\n".join([paragraph] * 6)

    doc = RAGDocument(
        id="doc-2",
        path=Path("long.md"),
        metadata={"source": "long.md"},
        blocks=[
            RAGBlock(
                id="blk-long",
                document_id="doc-2",
                text=long_text,
                metadata={"title": "Auth Guide"},
            )
        ],
    )

    chunks = RAGChunker().chunk_document(doc)

    assert len(chunks) > 1
    for idx, chunk in enumerate(chunks):
        assert chunk.id == f"blk-long:{idx}"
        assert chunk.chunk_index == idx
        assert chunk.metadata["chunk_index"] == idx
        assert chunk.metadata["total_chunks"] == len(chunks)
        assert chunk.metadata["title"] == "Auth Guide"
        if idx > 0:
            assert chunk.text.startswith("Auth Guide\n")


def test_chunk_documents_returns_chunks_from_all_documents() -> None:
    docs = [
        RAGDocument(
            id="doc-a",
            path=Path("a.txt"),
            metadata={"source": "a.txt"},
            blocks=[RAGBlock(id="blk-a", document_id="doc-a", text="Alpha", metadata={})],
        ),
        RAGDocument(
            id="doc-b",
            path=Path("b.txt"),
            metadata={"source": "b.txt"},
            blocks=[RAGBlock(id="blk-b", document_id="doc-b", text="Beta", metadata={})],
        ),
    ]

    chunks = RAGChunker().chunk_documents(docs)

    assert [c.document_id for c in chunks] == ["doc-a", "doc-b"]
    assert [c.text for c in chunks] == ["Alpha", "Beta"]
