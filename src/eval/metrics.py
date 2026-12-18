from __future__ import annotations

import math


def recall_at_k(
    retrieved_ids: list[str],
    relevant_ids: set[str],
    k: int,
) -> float:
    if not relevant_ids:
        return 0.0
    top_k = set(retrieved_ids[:k])
    return len(top_k & relevant_ids) / len(relevant_ids)


def mrr(retrieved_ids: list[str], relevant_ids: set[str]) -> float:
    for rank, rid in enumerate(retrieved_ids, start=1):
        if rid in relevant_ids:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(
    retrieved_ids: list[str],
    relevant_ids: set[str],
    k: int,
) -> float:
    dcg = 0.0
    for i, rid in enumerate(retrieved_ids[:k]):
        rel = 1.0 if rid in relevant_ids else 0.0
        dcg += rel / math.log2(i + 2)

    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_hits))

    if idcg == 0:
        return 0.0
    return dcg / idcg


def precision_at_k(
    retrieved_ids: list[str],
    relevant_ids: set[str],
    k: int,
) -> float:
    if k == 0:
        return 0.0
    top_k = set(retrieved_ids[:k])
    return len(top_k & relevant_ids) / k


def evaluate_retrieval(
    queries: list[dict],
    k_values: list[int] | None = None,
) -> dict:
    if k_values is None:
        k_values = [5, 10]

    results: dict[str, list[float]] = {}
    for k in k_values:
        results[f"recall@{k}"] = []
        results[f"ndcg@{k}"] = []
        results[f"precision@{k}"] = []
    results["mrr"] = []

    for q in queries:
        retrieved = q["retrieved_ids"]
        relevant = set(q["relevant_ids"])

        for k in k_values:
            results[f"recall@{k}"].append(recall_at_k(retrieved, relevant, k))
            results[f"ndcg@{k}"].append(ndcg_at_k(retrieved, relevant, k))
            results[f"precision@{k}"].append(precision_at_k(retrieved, relevant, k))

        results["mrr"].append(mrr(retrieved, relevant))

    summary: dict[str, float] = {}
    for metric, values in results.items():
        summary[metric] = sum(values) / len(values) if values else 0.0

    return summary
