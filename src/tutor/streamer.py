from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, cast

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from src.config import settings
from src.tutor.grounding import extract_citations
from src.tutor.prompt import RESPONSE_RESERVE, build_prompt

if TYPE_CHECKING:
    from src.retrieval.searcher import RetrievalResult

logger = logging.getLogger(__name__)

LLM_TIMEOUT = 30.0


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


async def stream_response(
    query: str,
    chunks: list[RetrievalResult],
    llm_client: AsyncOpenAI,
    history: list[dict[str, str]] | None = None,
) -> AsyncIterator[str]:
    yield _sse(
        "retrieval_done",
        {
            "chunks_found": len(chunks),
            "top_score": round(chunks[0].rrf_score, 4) if chunks else 0,
        },
    )

    if not chunks:
        yield _sse("llm_chunk", {"text": "No relevant content found in this textbook."})
        yield _sse("done", {"tokens_used": {"prompt": 0, "completion": 0}})
        return

    messages, prompt_tokens = build_prompt(query, chunks, history=history)

    try:
        stream = await llm_client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=cast(list[ChatCompletionMessageParam], messages),
            max_tokens=RESPONSE_RESERVE,
            temperature=0.3,
            stream=True,
            timeout=LLM_TIMEOUT,
        )
    except Exception:
        logger.exception("LLM streaming call failed")
        yield _sse("error", {"message": "LLM service temporarily unavailable"})
        return

    full_text = ""
    completion_tokens = 0

    async for chunk in stream:
        delta = chunk.choices[0].delta if chunk.choices else None
        if delta and delta.content:
            full_text += delta.content
            completion_tokens += 1
            yield _sse("llm_chunk", {"text": delta.content})

    citations = extract_citations(full_text, chunks)
    for c in citations:
        yield _sse("citation", c.model_dump())

    yield _sse(
        "done",
        {
            "tokens_used": {"prompt": prompt_tokens, "completion": completion_tokens},
        },
    )
