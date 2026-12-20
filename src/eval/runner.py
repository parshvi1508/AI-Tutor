"""Retrieval evaluation CLI runner.

Usage: python -m src.eval.runner --dataset eval/retrieval_test.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from uuid import UUID

from src.eval.metrics import evaluate_retrieval


async def run_evaluation(dataset_path: str, db_url: str) -> dict:
    data = json.loads(Path(dataset_path).read_text())
    questions = data.get("questions", [])
    if not questions:
        print("No questions in dataset")
        return {}

    import asyncpg

    pool = await asyncpg.create_pool(db_url, min_size=1, max_size=4)

    from src.indexing.embedder import Embedder
    from src.retrieval.searcher import hybrid_search

    embedder = Embedder()

    eval_queries: list[dict] = []
    try:
        for q in questions:
            doc_id = UUID(q["document_id"])
            results = await hybrid_search(
                q["query"],
                doc_id,
                pool,
                embedder,
                top_k=20,
            )
            retrieved_ids = [str(r.chunk_id) for r in results]
            eval_queries.append(
                {
                    "query": q["query"],
                    "retrieved_ids": retrieved_ids,
                    "relevant_ids": q["relevant_chunk_ids"],
                }
            )
    finally:
        await pool.close()

    summary = evaluate_retrieval(eval_queries, k_values=[5, 10])
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Retrieval evaluation")
    parser.add_argument("--dataset", required=True, help="Path to test JSON")
    parser.add_argument("--db-url", default=None, help="Database URL override")
    args = parser.parse_args()

    from src.config import settings

    db_url = args.db_url or settings.DATABASE_URL

    summary = asyncio.run(run_evaluation(args.dataset, db_url))

    print("\n=== Retrieval Evaluation Results ===")
    for metric, value in sorted(summary.items()):
        print(f"  {metric}: {value:.4f}")

    output_path = Path(args.dataset).with_suffix(".results.json")
    output_path.write_text(json.dumps(summary, indent=2))
    print(f"\nResults saved to {output_path}")


if __name__ == "__main__":
    main()
