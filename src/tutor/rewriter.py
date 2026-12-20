"""Rewrite follow-up questions using conversation history for better retrieval."""

import logging

from openai import AsyncOpenAI

from src.config import settings
from src.llm import helper_call_options

logger = logging.getLogger(__name__)

REWRITE_PROMPT = """Given the conversation history and a follow-up question, rewrite the follow-up as a standalone question that can be understood without the conversation history. Keep it concise. If the question is already standalone, return it unchanged.

Conversation:
{history}

Follow-up question: {question}

Rewritten question:"""

MAX_REWRITE_TOKENS = 100


async def rewrite_follow_up(
    question: str,
    history: list[dict[str, str]],
    llm_client: AsyncOpenAI,
) -> str:
    if not history:
        return question

    history_text = "\n".join(
        f"{'Student' if m['role'] == 'user' else 'Tutor'}: {m['content'][:200]}" for m in history[-6:]
    )

    try:
        completion = await llm_client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": REWRITE_PROMPT.format(
                        history=history_text,
                        question=question,
                    ),
                }
            ],
            temperature=0.0,
            timeout=10.0,
            **helper_call_options(MAX_REWRITE_TOKENS),
        )
        rewritten = (completion.choices[0].message.content or "").strip()
        if rewritten and len(rewritten) < 2000:
            # Never log student question/answer text (spec: no questions or
            # personal information in logs) -- lengths are enough to debug
            # this path without capturing content a log aggregator would store.
            logger.debug("Rewrote follow-up query (%d chars -> %d chars)", len(question), len(rewritten))
            return rewritten
    except Exception:
        logger.warning("Query rewrite failed, using original", exc_info=True)

    return question
