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
import csv

from ranx import Qrels, Run, evaluate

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
OUTPUT_CSV = ROOT_DIR / "knowledge_base" / "_eval" / "retrieval_eval_results.csv"
PROJECT_ID = "project-25da66b7-efb0-4357-a5e"
KS = [5, 10, 20]
STAGE_METRICS = {
    "retrieval": ("recall",),
    "rerank": ("precision", "mrr", "ndcg"),
}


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
                resp = await reranker.rerank(c["query"], chunks, top_k=KS[-1] * 3)
                rr_run[c["id"]] = to_files((r.metadata.get("source", ""), r.score) for r in resp.results)
    finally:
        await engine.dispose()

    runs = {
        "retrieval": Run(ret_run, name="retrieval"),
        "rerank": Run(rr_run, name="rerank"),
    }

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["stage", "k", "metric", "value"])
        for stage, metric_names in STAGE_METRICS.items():
            metrics = [f"{m}@{k}" for k in KS for m in metric_names]
            scores = evaluate(qrels, runs[stage], metrics)
            print(f"\n=== {stage.upper()} ===")
            header = "k".ljust(4) + "".join(m.rjust(12) for m in metric_names)
            print(header)
            for k in KS:
                row_vals = [round(scores[f"{m}@{k}"], 6) for m in metric_names]
                print(str(k).ljust(4) + "".join(f"{v:12.4f}" for v in row_vals))
                for m, v in zip(metric_names, row_vals):
                    writer.writerow([stage, k, m, v])

    print(f"\nРезультаты сохранены в {OUTPUT_CSV}")


if __name__ == "__main__":
    asyncio.run(main())
