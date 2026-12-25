"""Базовая оценка ретривала и реранкинга через ranx.

Релевантность задана на уровне файлов (knowledge_base/_eval/retrieval_eval.jsonl);
чанки приводятся к своему файлу (берётся лучший ранг).

    pip install ranx
    python scripts/eval_retrieval_rerank.py
"""

import asyncio
import json
import os
import pathlib
import sys

from ranx import Qrels, Run, compare, evaluate

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT_DIR), str(ROOT_DIR / "app")]
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:password@localhost:5432/mydatabase")
os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", str(ROOT_DIR / "secrets" / "gcp-key.json"))

from app.db import async_session, engine  # noqa: E402
from rag.core.embedder import GeminiEmbedder  # noqa: E402
from rag.core.parsing import QueryParser  # noqa: E402
from rag.core.repository import RAGRepository  # noqa: E402
from rag.schemas import SearchQuery  # noqa: E402
from rag.search_service.reranking import VertexReranker  # noqa: E402
from rag.search_service.retrieval import RAGRetrieval  # noqa: E402

DATASET = ROOT_DIR / "knowledge_base" / "_eval" / "retrieval_eval.jsonl"
PROJECT_ID = "project-25da66b7-efb0-4357-a5e"
METRICS = []

for K in [5, 10, 15, 20, 25, 30]:
    METRICS.append(f"precision@{K}")
    METRICS.append(f"recall@{K}")
    METRICS.append(f"mrr@{K}")
    METRICS.append(f"ndcg@{K}")


def to_files(pairs, root="knowledge_base/"):
    """[(source_path, score)] -> {relative_file: best score}."""
    res = {}
    for src, score in pairs:
        f = src.replace("\\", "/").split(root)[-1]
        res[f] = max(score, res.get(f, score))
    return res


async def main() -> None:
    cases = [json.loads(l) for l in DATASET.read_text(encoding="utf-8").splitlines() if l.strip()]
    qrels = Qrels({c["id"]: {f: 1 for f in c["relevant"]} for c in cases})
    ret_run, rr_run = {}, {}
    try:
        async with async_session() as session:
            retrieval = RAGRetrieval(QueryParser(), GeminiEmbedder(project_id=PROJECT_ID), RAGRepository(session))
            reranker = VertexReranker(project_id=PROJECT_ID)
            for c in cases:
                chunks = await retrieval.retrieve(SearchQuery(text=c["query"], top_k=30))
                ret_run[c["id"]] = to_files((x.chunk.metadata.get("source", ""), x.score) for x in chunks)
                resp = await reranker.rerank(c["query"], chunks, top_k=K * 3)
                rr_run[c["id"]] = to_files((r.metadata.get("source", ""), r.score) for r in resp.results)
    finally:
        await engine.dispose()

    runs = [Run(ret_run, name="retrieval"), Run(rr_run, name="rerank")]
    for r in runs:
        print(r.name, evaluate(qrels, r, METRICS))
    print(compare(qrels, runs, METRICS))


if __name__ == "__main__":
    asyncio.run(main())
