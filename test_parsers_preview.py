"""Mini script to preview parser output for one file of each supported type."""

from rag.indexer.parsers import Parser, parse_file


def main() -> None:
    files = Parser().discover_files()

    seen_ext: set[str] = set()
    sample_files = []
    for file_path in files:
        ext = file_path.suffix.lower()
        if ext not in seen_ext:
            seen_ext.add(ext)
            sample_files.append(file_path)

    for file_path in sample_files:
        doc = parse_file(file_path)
        print("=" * 80)
        print(f"FILE: {file_path} | TYPE: {doc.metadata.get('type')} | BLOCKS: {len(doc.blocks)}")
        print(f"DOC METADATA: {doc.metadata}\n")
        print("FIRST BLOCK:\n")
        if doc.blocks:
            first = doc.blocks[0]
            print(f"--- Block 0 metadata: {first.metadata}")
            print(first.text)
        print()


if __name__ == "__main__":
    main()
