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


class _RemoteCrossEncoder:
    """Scores pairs through embedding_service/ instead of in this process."""

    def __init__(self, base_url: str, model_name: str):
        self._base_url = base_url
        self._model_name = model_name

    def predict(self, pairs: list[tuple[str, str]]) -> list[float]:
        from src.indexing.inference_client import post_json

        payload = {"query": pairs[0][0], "passages": [p for _, p in pairs], "model": self._model_name}
        scores: list[float] = post_json(self._base_url, "/v1/rerank", payload)["scores"]
        if len(scores) != len(pairs):
            raise ValueError("Rerank service returned the wrong number of scores")
        return scores


class CrossEncoderReranker:
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        self._model_name = model_name
        self._model: Any = None

    def _load_model(self) -> None:
        if self._model is not None:
            return
        from src.config import settings

        if settings.EMBEDDING_SERVICE_URL:
            self._model = _RemoteCrossEncoder(settings.EMBEDDING_SERVICE_URL, self._model_name)
            return
        from src.indexing.onnx_backend import OnnxCrossEncoder

        logger.info("Loading cross-encoder: %s", self._model_name)
        self._model = OnnxCrossEncoder(self._model_name)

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
