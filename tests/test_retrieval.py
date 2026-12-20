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


async def test_page_specific_heading_and_ocr(db_pool):
    from src.retrieval.searcher import _keyword_search
    from src.tutor.inspection import warnings_for

    doc = await db_pool.fetchval(
        "INSERT INTO documents(filename,checksum_sha256) VALUES ('scan.pdf','ocr-test') RETURNING document_id"
    )
    for page, confidence in [(1, None), (2, 0.4), (3, 0.96)]:
        await db_pool.execute(
            "INSERT INTO pages(document_id,page_number,raw_text,ocr_confidence) VALUES ($1,$2,'text',$3)",
            doc,
            page,
            confidence,
        )
    for order, title in enumerate(["Chapter 1", "Section A", "Chapter 2"]):
        block = await db_pool.fetchval(
            "INSERT INTO content_blocks(document_id,block_type,content,page_number,sequence_order) VALUES ($1,'heading',$2,1,$3) RETURNING block_id",
            doc,
            title,
            order,
        )
        if order == 1:
            await db_pool.execute(
                "INSERT INTO chunks(document_id,content,token_count,source_pages,source_block_ids,parent_heading,chunk_index) VALUES ($1,'sunlight',1,ARRAY[1,2,3],$2,'Section A',0)",
                doc,
                [block],
            )
    results = await _keyword_search("sunlight", doc, db_pool)
    assert results[0].chapter == "Chapter 1"
    assert results[0].parent_heading == "Section A"
    assert results[0].low_ocr_pages == (2,)
    assert warnings_for(results) == ["Page 2: low OCR confidence. Check the original scan."]
