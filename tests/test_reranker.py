from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest

from src.retrieval.reranker import CrossEncoderReranker


@dataclass
class FakeResult:
    chunk_id: UUID
    content: str
    source_pages: list[int]
    parent_heading: str | None
    semantic_score: float
    keyword_score: float
    rrf_score: float
    token_count: int
    cross_encoder_score: float = 0.0


def _result(content: str, rrf: float = 0.5) -> FakeResult:
    return FakeResult(
        chunk_id=uuid4(),
        content=content,
        source_pages=[1],
        parent_heading=None,
        semantic_score=0.0,
        keyword_score=0.0,
        rrf_score=rrf,
        token_count=10,
    )


class FakeCrossEncoderModel:
    """Stands in for OnnxCrossEncoder: maps content to a
    fixed relevance score instead of running a real model."""

    def __init__(self, scores_by_content: dict[str, float]):
        self._scores = scores_by_content

    def predict(self, pairs):
        return [self._scores.get(content, 0.0) for _, content in pairs]


def _reranker_with_fake_model(scores_by_content: dict[str, float]) -> CrossEncoderReranker:
    reranker = CrossEncoderReranker.__new__(CrossEncoderReranker)
    reranker._model_name = "fake"
    reranker._model = FakeCrossEncoderModel(scores_by_content)
    return reranker


class TestCrossEncoderReranker:
    def test_reorders_by_relevance_score(self):
        results = [_result("irrelevant passage"), _result("highly relevant passage")]
        reranker = _reranker_with_fake_model({"irrelevant passage": 0.1, "highly relevant passage": 0.95})

        ranked = reranker.rerank_sync("query", results, top_k=10)

        assert ranked[0].content == "highly relevant passage"
        assert ranked[0].cross_encoder_score == 0.95
        assert ranked[1].cross_encoder_score == 0.1

    def test_truncates_to_top_k(self):
        results = [_result(f"passage {i}") for i in range(5)]
        scores = {f"passage {i}": float(i) for i in range(5)}
        reranker = _reranker_with_fake_model(scores)

        ranked = reranker.rerank_sync("query", results, top_k=2)

        assert len(ranked) == 2
        assert ranked[0].content == "passage 4"
        assert ranked[1].content == "passage 3"

    def test_empty_results_returns_empty(self):
        reranker = _reranker_with_fake_model({})
        assert reranker.rerank_sync("query", [], top_k=10) == []

    def test_sets_cross_encoder_score_on_every_result(self):
        results = [_result("a"), _result("b"), _result("c")]
        reranker = _reranker_with_fake_model({"a": 0.2, "b": 0.5, "c": 0.9})

        ranked = reranker.rerank_sync("query", results, top_k=10)

        assert {r.content: r.cross_encoder_score for r in ranked} == {"a": 0.2, "b": 0.5, "c": 0.9}

    @pytest.mark.asyncio
    async def test_real_model_loads_if_installed(self):
        """Smoke test against the real cross-encoder; skipped if
        the model weights aren't available (mirrors tests/test_embedding.py)."""
        reranker = CrossEncoderReranker()
        results = [_result("Paris is the capital of France."), _result("Bananas are yellow.")]
        try:
            ranked = reranker.rerank_sync("What is the capital of France?", results, top_k=2)
        except Exception:
            pytest.skip("cross-encoder model not available")
        assert len(ranked) == 2
        assert ranked[0].content == "Paris is the capital of France."

    def test_delegates_to_inference_service_when_configured(self, monkeypatch):
        from src.config import settings

        calls = []

        def fake_post(base_url, path, payload):
            calls.append((base_url, path, payload["passages"]))
            return {"scores": [0.1, 0.9]}

        monkeypatch.setattr(settings, "EMBEDDING_SERVICE_URL", "http://embedding-service:8002")
        monkeypatch.setattr("src.indexing.inference_client.post_json", fake_post)

        ranked = CrossEncoderReranker().rerank_sync("q", [_result("low"), _result("high")], top_k=1)

        assert [r.content for r in ranked] == ["high"]
        assert calls == [("http://embedding-service:8002", "/v1/rerank", ["low", "high"])]
