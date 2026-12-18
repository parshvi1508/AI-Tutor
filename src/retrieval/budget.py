from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.retrieval.searcher import RetrievalResult


def enforce_token_budget(
    results: list[RetrievalResult],
    budget: int = 3000,
) -> list[RetrievalResult]:
    if not results:
        return []

    included: list[RetrievalResult] = []
    total_tokens = 0

    for result in results:
        if total_tokens + result.token_count > budget and included:
            break
        included.append(result)
        total_tokens += result.token_count

    if not included:
        included.append(results[0])

    return included
