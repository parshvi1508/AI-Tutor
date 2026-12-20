from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, cast
from uuid import UUID

from openai import AsyncOpenAI, RateLimitError
from openai.types.chat import ChatCompletionMessageParam

from src.config import settings
from src.models.query import TokenUsage
from src.tutor.prompt import RESPONSE_RESERVE, _encoder, build_prompt
from src.tutor.responder import finalize_response

if TYPE_CHECKING:
    import redis.asyncio as aioredis

    from src.retrieval.searcher import RetrievalResult

logger = logging.getLogger(__name__)

# Overall budget for a single stream: covers a slow/stalled provider
# connection that neither errors nor sends chunks, which llm_client's own
# per-call timeout does not catch once streaming has started.
STREAM_TIMEOUT = 60.0


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


async def stream_response(
    query: str,
    chunks: list[RetrievalResult],
    llm_client: AsyncOpenAI,
    history: list[dict[str, str]] | None = None,
    *,
    redis_client: aioredis.Redis | None = None,
    user_id: UUID | None = None,
    document_id: UUID | None = None,
    session_id: str | None = None,
    learning_level: str | None = None,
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
        yield _sse(
            "done",
            {
                "grounding_status": "insufficient",
                "insufficient_evidence": True,
                "tokens_used": {"prompt": 0, "completion": 0},
            },
        )
        return

    messages, prompt_tokens = build_prompt(query, chunks, history=history, learning_level=learning_level)

    try:
        stream = await llm_client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=cast(list[ChatCompletionMessageParam], messages),
            max_tokens=RESPONSE_RESERVE,
            temperature=0.3,
            stream=True,
            timeout=settings.LLM_TIMEOUT_SECONDS,
        )
    except RateLimitError:
        logger.exception("LLM provider quota exhausted")
        yield _sse("error", {"message": "The tutor has reached its AI usage limit. Please try again later."})
        return
    except Exception:
        logger.exception("LLM streaming call failed")
        yield _sse("error", {"message": "LLM service temporarily unavailable"})
        return

    full_text = ""
    completion_tokens = 0

    try:
        stream_iter = stream.__aiter__()
        while True:
            try:
                chunk = await asyncio.wait_for(stream_iter.__anext__(), timeout=STREAM_TIMEOUT)
            except StopAsyncIteration:
                break
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                full_text += delta.content
                completion_tokens += len(_encoder.encode(delta.content))
                yield _sse("llm_chunk", {"text": delta.content})
    except TimeoutError:
        logger.error("LLM stream stalled past %ss", STREAM_TIMEOUT)
        yield _sse("error", {"message": "Response generation timed out"})
        if not full_text:
            return
    except asyncio.CancelledError:
        # Client disconnected mid-stream: nothing to send, nothing to
        # persist (no completed exchange happened), just stop cleanly.
        logger.info("Client disconnected mid-stream for document %s", document_id)
        raise

    if not full_text.strip():
        full_text = "Unable to generate a response. Please try rephrasing your question."
        yield _sse("llm_chunk", {"text": full_text})

    tokens_used = TokenUsage(prompt=prompt_tokens, completion=completion_tokens)
    final = await finalize_response(full_text, chunks, tokens_used, llm_client, redis_client)

    for c in final.citations:
        yield _sse("citation", c.model_dump())

    if redis_client is not None and session_id and user_id is not None and document_id is not None:
        from src.tutor.session import store_exchange

        await store_exchange(redis_client, user_id, document_id, session_id, query, final.answer)

    yield _sse(
        "done",
        {
            "answer": final.answer,
            "explanation": final.explanation,
            "example": final.example,
            "follow_up_question": final.follow_up_question,
            "grounding_status": final.grounding_status,
            "insufficient_evidence": final.insufficient_evidence,
            "tokens_used": final.tokens_used.model_dump(),
        },
    )
