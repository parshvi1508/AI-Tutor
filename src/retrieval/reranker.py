from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.retrieval.searcher import RetrievalResult

logger = logging.getLogger(__name__)

RRF_K = 60


def reciprocal_rank_fusion(
    semantic_results: list[RetrievalResult],
    keyword_results: list[RetrievalResult],
    k: int = RRF_K,
) -> list[RetrievalResult]:
    score_map: dict[str, float] = {}
    result_map: dict[str, RetrievalResult] = {}

    for rank, r in enumerate(semantic_results, start=1):
        cid = str(r.chunk_id)
        score_map[cid] = score_map.get(cid, 0.0) + 1.0 / (k + rank)
        if cid not in result_map:
            result_map[cid] = r

    for rank, r in enumerate(keyword_results, start=1):
        cid = str(r.chunk_id)
        score_map[cid] = score_map.get(cid, 0.0) + 1.0 / (k + rank)
        if cid in result_map:
            existing = result_map[cid]
            result_map[cid] = _merge_scores(existing, r)
        else:
            result_map[cid] = r

    for cid, result in result_map.items():
        result.rrf_score = score_map[cid]

    ranked = sorted(
        result_map.values(),
        key=lambda r: (-r.rrf_score, r.token_count),
    )
    return ranked


def _merge_scores(semantic: RetrievalResult, keyword: RetrievalResult) -> RetrievalResult:
    semantic.keyword_score = keyword.keyword_score
    return semantic


class CrossEncoderReranker:
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        self._model_name = model_name
        self._model: Any = None

    def _load_model(self) -> None:
        if self._model is not None:
            return
        from sentence_transformers import CrossEncoder

        logger.info("Loading cross-encoder: %s", self._model_name)
        self._model = CrossEncoder(self._model_name)

    def rerank_sync(
        self,
        query: str,
        results: list[RetrievalResult],
        top_k: int = 10,
    ) -> list[RetrievalResult]:
        if not results:
            return []
        self._load_model()
        pairs = [(query, r.content) for r in results]
        scores = self._model.predict(pairs)
        for i, r in enumerate(results):
            r.cross_encoder_score = float(scores[i])
        ranked = sorted(results, key=lambda r: -r.cross_encoder_score)
        return ranked[:top_k]
