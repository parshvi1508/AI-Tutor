from __future__ import annotations

import logging
from typing import TYPE_CHECKING, cast

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from src.config import settings
from src.models.query import QueryResponse, RetrievalScore, TokenUsage
from src.tutor.grounding import (
    check_grounding,
    check_prompt_injection,
    extract_citations,
    strip_ungrounded_citations,
)
from src.tutor.prompt import RESPONSE_RESERVE, build_prompt

if TYPE_CHECKING:
    from src.retrieval.searcher import RetrievalResult

logger = logging.getLogger(__name__)

GENERIC_REJECTION = (
    "I can only help with questions about your textbook. Please ask a question related to the textbook content."
)

LLM_TIMEOUT = 30.0


async def generate_response(
    query: str,
    chunks: list[RetrievalResult],
    llm_client: AsyncOpenAI,
    history: list[dict[str, str]] | None = None,
) -> QueryResponse:
    messages, prompt_tokens = build_prompt(query, chunks, history=history)

    from src.observability.tracing import get_tracer

    tracer = get_tracer()

    try:
        with tracer.start_as_current_span("llm.generate_response"):
            completion = await llm_client.chat.completions.create(
                model=settings.LLM_MODEL,
                messages=cast(list[ChatCompletionMessageParam], messages),
                max_tokens=RESPONSE_RESERVE,
                temperature=0.3,
                timeout=LLM_TIMEOUT,
            )
    except Exception:
        logger.exception("LLM call failed")
        raise

    response_text = completion.choices[0].message.content or ""

    if not response_text.strip():
        try:
            completion = await llm_client.chat.completions.create(
                model=settings.LLM_MODEL,
                messages=cast(list[ChatCompletionMessageParam], messages),
                max_tokens=RESPONSE_RESERVE,
                temperature=0.5,
                timeout=LLM_TIMEOUT,
            )
            response_text = completion.choices[0].message.content or ""
        except Exception:
            logger.exception("LLM retry failed")

    if not response_text.strip():
        response_text = "Unable to generate a response. Please try rephrasing your question."

    if check_prompt_injection(response_text):
        response_text = GENERIC_REJECTION

    grounding = check_grounding(response_text, chunks)

    if grounding.has_ungrounded_citations:
        invalid_pages = {p for c in grounding.invalid_citations for p in c.page_numbers}
        response_text = strip_ungrounded_citations(response_text, invalid_pages)
        response_text += (
            "\n\nNote: Some citations were removed because they referenced pages not found in the provided excerpts."
        )

    citations = extract_citations(response_text, chunks)
    insufficient = any(
        phrase in response_text.lower()
        for phrase in [
            "don't have enough information",
            "not enough information",
            "insufficient",
        ]
    )

    usage = completion.usage
    tokens_used = TokenUsage(
        prompt=usage.prompt_tokens if usage else prompt_tokens,
        completion=usage.completion_tokens if usage else 0,
    )

    retrieval_scores = [RetrievalScore(chunk_id=c.chunk_id, rrf_score=c.rrf_score) for c in chunks]

    parsed = _parse_structured_response(response_text)

    grounding_status = "insufficient" if insufficient else "supported"
    if grounding.has_ungrounded_citations:
        grounding_status = "partial"

    return QueryResponse(
        answer=parsed["answer"],
        explanation=parsed["explanation"],
        example=parsed["example"],
        follow_up_question=parsed["follow_up"],
        citations=citations,
        grounding_status=grounding_status,
        insufficient_evidence=insufficient,
        tokens_used=tokens_used,
        retrieval_scores=retrieval_scores,
    )


def _parse_structured_response(text: str) -> dict:
    import re

    sections: dict[str, str | list[str] | None] = {
        "answer": "",
        "explanation": [],
        "example": None,
        "follow_up": None,
    }

    explanation_match = re.search(
        r"##\s*Explanation\s*\n(.*?)(?=##|\Z)",
        text,
        re.DOTALL | re.IGNORECASE,
    )
    example_match = re.search(
        r"##\s*Example\s*\n(.*?)(?=##|\Z)",
        text,
        re.DOTALL | re.IGNORECASE,
    )
    follow_up_match = re.search(
        r"##\s*Follow[- ]?up\s*\n(.*?)(?=##|\Z)",
        text,
        re.DOTALL | re.IGNORECASE,
    )
    answer_match = re.search(
        r"##\s*Answer\s*\n(.*?)(?=##|\Z)",
        text,
        re.DOTALL | re.IGNORECASE,
    )

    if answer_match:
        sections["answer"] = answer_match.group(1).strip()
    else:
        sections["answer"] = text.strip()

    if explanation_match:
        lines = explanation_match.group(1).strip().splitlines()
        sections["explanation"] = [ln.lstrip("- •*").strip() for ln in lines if ln.strip()]

    if example_match:
        sections["example"] = example_match.group(1).strip() or None

    if follow_up_match:
        sections["follow_up"] = follow_up_match.group(1).strip() or None

    return sections
