from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

import tiktoken
from openai import AsyncOpenAI

from src.config import settings
from src.llm import helper_call_options

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

LLM_TIMEOUT = 10.0
MAX_SUBQUERIES = 4

_encoder = tiktoken.get_encoding("cl100k_base")

MULTI_HOP_PATTERNS = (
    "compare",
    "contrast",
    "relationship between",
    "differ",
    "difference between",
    "versus",
    " vs ",
)

HYDE_PROMPT = (
    "Given this question about a textbook, write a short hypothetical passage "
    "(2-3 sentences) that would answer it, as if it were extracted from the textbook. "
    "Do not mention that it is hypothetical.\n\nQuestion: {query}"
)

SUBQUERY_PROMPT = (
    "Break this question into {max_n} or fewer standalone sub-questions, one per "
    "concept being compared or related, so each can be looked up independently in a "
    "textbook. Reply with one sub-question per line, no numbering, no extra text.\n\n"
    "Question: {query}"
)


def count_tokens(text: str) -> int:
    return len(_encoder.encode(text))


def is_vague_query(query: str, max_tokens: int | None = None) -> bool:
    threshold = max_tokens if max_tokens is not None else settings.HYDE_MAX_QUERY_TOKENS
    return count_tokens(query) < threshold


def is_multi_hop(query: str) -> bool:
    lowered = query.lower()
    return any(pattern in lowered for pattern in MULTI_HOP_PATTERNS)


async def generate_hyde_passage(query: str, llm_client: AsyncOpenAI) -> str | None:
    """Generate a hypothetical answer passage to embed instead of the raw query.

    Falls back to None (caller should use direct embedding) if the LLM call fails.
    """
    try:
        completion = await llm_client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[{"role": "user", "content": HYDE_PROMPT.format(query=query)}],
            temperature=0.3,
            timeout=LLM_TIMEOUT,
            **helper_call_options(120),
        )
        text = (completion.choices[0].message.content or "").strip()
        return text or None
    except Exception:
        logger.warning("HyDE generation failed, falling back to direct embedding", exc_info=True)
        return None


async def split_subqueries(query: str, llm_client: AsyncOpenAI) -> list[str]:
    """Split a multi-hop question into independently-retrievable sub-questions.

    Falls back to [query] if the LLM call fails or returns nothing usable.
    """
    try:
        completion = await llm_client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": SUBQUERY_PROMPT.format(query=query, max_n=MAX_SUBQUERIES),
                }
            ],
            temperature=0.0,
            timeout=LLM_TIMEOUT,
            **helper_call_options(200),
        )
        text = completion.choices[0].message.content or ""
    except Exception:
        logger.warning("Multi-hop sub-query split failed, using original query", exc_info=True)
        return [query]

    lines = [re.sub(r"^\s*[-•*\d]+[.)]\s*", "", ln).strip() for ln in text.splitlines()]
    subqueries = [ln for ln in lines if ln]

    if not subqueries:
        return [query]
    return subqueries[:MAX_SUBQUERIES]
