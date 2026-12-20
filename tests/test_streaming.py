import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from src.retrieval.searcher import RetrievalResult
from src.tutor.streamer import _sse, stream_response


def _result(content: str, pages: list[int], rrf: float = 0.8) -> RetrievalResult:
    return RetrievalResult(
        chunk_id=uuid4(),
        content=content,
        source_pages=pages,
        parent_heading=None,
        semantic_score=0.0,
        keyword_score=0.0,
        rrf_score=rrf,
        token_count=20,
    )


class FakeDelta:
    def __init__(self, content: str | None):
        self.content = content


class FakeChoice:
    def __init__(self, content: str | None):
        self.delta = FakeDelta(content)


class FakeChunk:
    def __init__(self, content: str | None):
        self.choices = [FakeChoice(content)]


class FakeStream:
    def __init__(self, pieces: list[str | None]):
        self._pieces = pieces

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        for piece in self._pieces:
            yield FakeChunk(piece)


class FakeCompletions:
    def __init__(self, pieces: list[str | None] | None = None, raise_error: bool = False):
        self._pieces = pieces or []
        self._raise_error = raise_error

    async def create(self, **kwargs):
        if self._raise_error:
            raise RuntimeError("LLM unavailable")
        if not kwargs.get("stream"):
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='[{"id":1,"verdict":"entailed"}]'))]
            )
        self.prompt = kwargs["messages"][0]["content"]
        return FakeStream(self._pieces)


class FakeChat:
    def __init__(self, completions: FakeCompletions):
        self.completions = completions


class FakeLLMClient:
    def __init__(self, pieces: list[str | None] | None = None, raise_error: bool = False):
        self.chat = FakeChat(FakeCompletions(pieces, raise_error))


def _parse_sse_events(raw: str) -> list[tuple[str, dict]]:
    events = []
    for block in raw.strip().split("\n\n"):
        if not block.strip():
            continue
        lines = block.splitlines()
        event_line = next(ln for ln in lines if ln.startswith("event: "))
        data_line = next(ln for ln in lines if ln.startswith("data: "))
        events.append((event_line[len("event: ") :], json.loads(data_line[len("data: ") :])))
    return events


class TestSSEFormat:
    def test_sse_format_has_event_and_data_lines(self):
        raw = _sse("llm_chunk", {"text": "hello"})
        assert raw == 'event: llm_chunk\ndata: {"text": "hello"}\n\n'

    def test_sse_data_is_valid_json(self):
        raw = _sse("done", {"tokens_used": {"prompt": 1, "completion": 2}})
        data_line = raw.splitlines()[1]
        parsed = json.loads(data_line[len("data: ") :])
        assert parsed == {"tokens_used": {"prompt": 1, "completion": 2}}


class TestStreamResponse:
    @pytest.mark.asyncio
    async def test_no_chunks_yields_retrieval_done_then_done(self):
        client = FakeLLMClient()
        events = [e async for e in stream_response("a query", [], client)]
        parsed = _parse_sse_events("".join(events))
        names = [name for name, _ in parsed]
        assert names == ["retrieval_done", "llm_chunk", "done"]
        assert parsed[0][1]["chunks_found"] == 0

    @pytest.mark.asyncio
    async def test_partial_response_streams_llm_chunks_and_citation(self):
        chunk = _result("Paris is the capital of France.", [42])
        client = FakeLLMClient(pieces=["The capital ", "is [Page 42].", None])

        events = [e async for e in stream_response("What is the capital?", [chunk], client)]
        parsed = _parse_sse_events("".join(events))
        names = [name for name, _ in parsed]

        assert names[0] == "retrieval_done"
        assert names.count("llm_chunk") == 2
        assert "citation" in names
        assert names[-1] == "done"

        llm_texts = [data["text"] for name, data in parsed if name == "llm_chunk"]
        assert llm_texts == ["The capital ", "is [Page 42]."]

        citation = next(data for name, data in parsed if name == "citation")
        assert citation["page_numbers"] == [42]

        done = next(data for name, data in parsed if name == "done")
        assert done["tokens_used"]["completion"] > 0

    @pytest.mark.asyncio
    async def test_llm_failure_yields_error_event(self):
        chunk = _result("some content", [1])
        client = FakeLLMClient(raise_error=True)

        events = [e async for e in stream_response("query", [chunk], client)]
        parsed = _parse_sse_events("".join(events))
        names = [name for name, _ in parsed]

        assert "error" in names
        assert "done" not in names


@pytest.mark.parametrize(
    ("mode", "output", "key", "value"),
    [
        (
            "summary",
            "## Summary\nParis [Page 42]\n## Key Points\n- The capital [Page 42]",
            "key_points",
            ["The capital [Page 42]"],
        ),
        (
            "step_by_step",
            "## Topic\nFrance\n## Prerequisites\n- Maps\n## Steps\n1. Find Paris [Page 42]",
            "steps",
            ["Find Paris [Page 42]"],
        ),
        ("answer", "## Answer\nParis is in France [Page 42].", "answer", "Paris is in France [Page 42]."),
        (
            "quiz",
            "Q1: Capital of France? [Page 42]\nA) Rome\nB) Paris\nC) Lima\nD) Oslo\nANSWER: B\nEXPLANATION: Paris is the capital.",
            "quiz_questions",
            "Paris",
        ),
    ],
)
async def test_final_snapshot(mode, output, key, value):
    chunk = _result("Paris is the capital of France. " * 3000, [41, 42])
    chunk.low_ocr_pages = (42,)
    chunk.ocr_confidence = 0.4
    chunk.retrieval_strategy = "hyde"
    client = FakeLLMClient([output])
    events = _parse_sse_events(
        "".join([e async for e in stream_response("France", [chunk, _result("Excluded", [99])], client, mode=mode)])
    )
    event, done = events[-1]
    assert event == "done" and done["mode"] == mode
    assert done["retrieval_strategy"] == "hyde"
    assert len(done["evidence"]) == len(done["retrieval_scores"]) == 1
    evidence = done["evidence"][0]
    assert evidence["low_ocr_pages"] == [42]
    assert evidence["content"] in client.chat.completions.prompt and len(evidence["content"]) < len(chunk.content)
    assert "Excluded" not in client.chat.completions.prompt
    assert done["citations"][0]["page_numbers"] == [42]
    if mode == "quiz":
        assert not any(name == "llm_chunk" for name, _ in events)
        assert done[key][0]["correct_answer"] == value
        assert done[key][0]["page_references"] == [42]
    else:
        assert done[key] == value


async def test_missing_page_is_distinct_from_failed_verification():
    client = FakeLLMClient(["Paris is the capital of France [Page 42]. Fiction [Page 88]."])
    events = _parse_sse_events(
        "".join(
            [e async for e in stream_response("France", [_result("Paris is the capital of France.", [42])], client)]
        )
    )
    result = events[-1][1]
    assert result["invalid_pages"] == [88]
    assert result["claim_verifications"][-1]["method"] == "missing_page"
    assert "[Page 88]" not in result["answer"]


async def test_authenticated_quiz_route(app_client, db_pool, monkeypatch):
    from unittest.mock import AsyncMock

    from src.api import routes
    from src.retrieval import searcher

    registration = await app_client.post(
        "/v1/auth/register",
        json={"email": "quizroute@example.com", "password": "testpassword123", "accepted_terms": True},
    )
    auth = registration.json()
    doc = await db_pool.fetchval(
        "INSERT INTO documents(filename,checksum_sha256,owner_id,processing_status) VALUES ('test.pdf','quiz-route',$1,'completed') RETURNING document_id",
        auth["user_id"],
    )
    retrieve = AsyncMock(return_value=[_result("Paris is the capital of France.", [5])])
    monkeypatch.setattr(searcher, "retrieve_for_query", retrieve)
    client = FakeLLMClient(
        [
            "Q1: Capital of France? [Page 5]\nA) Rome\nB) Paris\nC) Lima\nD) Oslo\nANSWER: B\nEXPLANATION: Paris is the capital."
        ]
    )
    monkeypatch.setattr(routes, "get_llm_client", lambda: client)
    response = await app_client.post(
        "/v1/query/stream",
        json={"document_id": str(doc), "query": "France", "mode": "quiz"},
        headers={"Authorization": "Bearer " + auth["access_token"]},
    )
    assert response.status_code == 200
    events = _parse_sse_events(response.text)
    assert events[-1][0] == "done"
    assert events[-1][1]["quiz_questions"][0]["correct_answer"] == "Paris"
    assert "creating a quiz" in client.chat.completions.prompt
    retrieve.assert_awaited_once()


@pytest.mark.parametrize("mode", ["answer", "quiz", "summary", "step_by_step"])
async def test_json_and_stream_agree(mode):
    from unittest.mock import AsyncMock

    from src.tutor.responder import generate_response

    chunk = _result("The capital of France is Paris.", [2])
    text = {
        "answer": "The capital of France is Paris [Page 2].",
        "quiz": "Q1: France capital? [Page 2]\nA) Paris\nB) Rome\nC) Lima\nD) Oslo\nANSWER: A\nEXPLANATION: France has Paris as capital.",
        "summary": "## Summary\nThe capital of France is Paris [Page 2].\n## Key Points\n- Paris [Page 2]",
        "step_by_step": "## Topic\nFrance\n## Steps\n1. Find Paris [Page 2]",
    }[mode]
    client = FakeLLMClient([text])
    stream = _parse_sse_events("".join([e async for e in stream_response("France", [chunk], client, mode=mode)]))
    final = stream[-1][1]
    json_client = AsyncMock()
    generated = SimpleNamespace(usage=None, choices=[SimpleNamespace(message=SimpleNamespace(content=text))])
    verification = await client.chat.completions.create()
    json_client.chat.completions.create.side_effect = [generated, verification]
    result = await generate_response("France", [chunk], json_client, mode=mode)
    assert final["tokens_used"]["completion"] > 0
    assert result.model_dump(mode="json", exclude={"tokens_used"}) == {
        k: v for k, v in final.items() if k != "tokens_used"
    }
