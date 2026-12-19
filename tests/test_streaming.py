import json
from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest

from src.tutor.streamer import _sse, stream_response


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


def _result(content: str, pages: list[int], rrf: float = 0.8) -> FakeResult:
    return FakeResult(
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
        assert kwargs["stream"] is True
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
        assert done["tokens_used"]["completion"] == 2

    @pytest.mark.asyncio
    async def test_llm_failure_yields_error_event(self):
        chunk = _result("some content", [1])
        client = FakeLLMClient(raise_error=True)

        events = [e async for e in stream_response("query", [chunk], client)]
        parsed = _parse_sse_events("".join(events))
        names = [name for name, _ in parsed]

        assert "error" in names
        assert "done" not in names
