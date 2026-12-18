from dataclasses import dataclass
from uuid import UUID, uuid4

from src.retrieval.budget import enforce_token_budget
from src.retrieval.reranker import reciprocal_rank_fusion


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


def _result(
    cid: UUID | None = None,
    sem: float = 0.0,
    kw: float = 0.0,
    tokens: int = 100,
) -> FakeResult:
    return FakeResult(
        chunk_id=cid or uuid4(),
        content="text",
        source_pages=[1],
        parent_heading=None,
        semantic_score=sem,
        keyword_score=kw,
        rrf_score=0.0,
        token_count=tokens,
    )


class TestRRF:
    def test_disjoint_results(self):
        sem = [_result(sem=0.9), _result(sem=0.8)]
        kw = [_result(kw=0.5), _result(kw=0.4)]
        fused = reciprocal_rank_fusion(sem, kw)
        assert len(fused) == 4

    def test_overlapping_boosted(self):
        shared_id = uuid4()
        sem = [_result(cid=shared_id, sem=0.9)]
        kw = [_result(cid=shared_id, kw=0.5)]
        fused = reciprocal_rank_fusion(sem, kw)
        assert len(fused) == 1
        assert fused[0].rrf_score > 1.0 / (60 + 1)

    def test_empty_inputs(self):
        fused = reciprocal_rank_fusion([], [])
        assert fused == []

    def test_one_side_empty(self):
        sem = [_result(sem=0.9)]
        fused = reciprocal_rank_fusion(sem, [])
        assert len(fused) == 1

    def test_scores_descending(self):
        sem = [_result(sem=0.9 - i * 0.1) for i in range(5)]
        kw = [_result(kw=0.5 - i * 0.1) for i in range(5)]
        fused = reciprocal_rank_fusion(sem, kw)
        for i in range(len(fused) - 1):
            assert fused[i].rrf_score >= fused[i + 1].rrf_score


class TestBudget:
    def test_all_fit(self):
        results = [_result(tokens=100) for _ in range(3)]
        budgeted = enforce_token_budget(results, budget=500)
        assert len(budgeted) == 3

    def test_budget_exceeded(self):
        results = [_result(tokens=200) for _ in range(5)]
        budgeted = enforce_token_budget(results, budget=500)
        assert len(budgeted) == 2

    def test_at_least_one(self):
        results = [_result(tokens=1000)]
        budgeted = enforce_token_budget(results, budget=100)
        assert len(budgeted) == 1

    def test_empty_results(self):
        budgeted = enforce_token_budget([], budget=1000)
        assert budgeted == []

    def test_exact_budget(self):
        results = [_result(tokens=100), _result(tokens=100)]
        budgeted = enforce_token_budget(results, budget=200)
        assert len(budgeted) == 2
