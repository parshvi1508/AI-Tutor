from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING, cast

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from src.config import settings
from src.models.query import QueryResponse, QuizQuestion, RetrievalScore, TokenUsage
from src.tutor.grounding import (
    check_grounding,
    check_prompt_injection,
    extract_citations,
    normalize_page_references,
    strip_ungrounded_citations,
)
from src.tutor.prompt import RESPONSE_RESERVE, build_prompt

if TYPE_CHECKING:
    import redis.asyncio as aioredis

    from src.retrieval.searcher import RetrievalResult

logger = logging.getLogger(__name__)

GENERIC_REJECTION = (
    "I can only help with questions about your textbook. Please ask a question related to the textbook content."
)


async def generate_response(
    query: str,
    chunks: list[RetrievalResult],
    llm_client: AsyncOpenAI,
    history: list[dict[str, str]] | None = None,
    learning_level: str | None = None,
    mode: str | None = None,
    redis_client: aioredis.Redis | None = None,
) -> QueryResponse:
    messages, prompt_tokens = build_prompt(query, chunks, history=history, learning_level=learning_level, mode=mode)

    from src.observability.tracing import get_tracer

    tracer = get_tracer()

    try:
        with tracer.start_as_current_span("llm.generate_response"):
            completion = await llm_client.chat.completions.create(
                model=settings.LLM_MODEL,
                messages=cast(list[ChatCompletionMessageParam], messages),
                max_tokens=RESPONSE_RESERVE,
                temperature=0.3,
                timeout=settings.LLM_TIMEOUT_SECONDS,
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
                timeout=settings.LLM_TIMEOUT_SECONDS,
            )
            response_text = completion.choices[0].message.content or ""
        except Exception:
            logger.exception("LLM retry failed")

    if not response_text.strip():
        response_text = "Unable to generate a response. Please try rephrasing your question."

    usage = completion.usage
    tokens_used = TokenUsage(
        prompt=usage.prompt_tokens if usage else prompt_tokens,
        completion=usage.completion_tokens if usage else 0,
    )

    return await finalize_response(response_text, chunks, tokens_used, llm_client, redis_client, mode)


async def finalize_response(
    response_text: str,
    chunks: list[RetrievalResult],
    tokens_used: TokenUsage,
    llm_client: AsyncOpenAI | None = None,
    redis_client: aioredis.Redis | None = None,
    mode: str | None = None,
) -> QueryResponse:
    """Grounding/citation validation and structured-section parsing shared by
    the streaming and non-streaming response paths, so a streamed answer gets
    the same hallucinated-citation stripping and grounding_status computation
    as a non-streamed one instead of raw, unvalidated text. `llm_client` (when
    given) lets check_grounding semantically verify the ambiguous citations
    instead of falling back to word-overlap alone. `mode` picks the
    structured-response parser: quiz mode gets quiz_questions instead of the
    answer/explanation/example/follow-up sections."""
    if check_prompt_injection(response_text):
        response_text = GENERIC_REJECTION

    response_text = normalize_page_references(response_text)
    grounding = await check_grounding(response_text, chunks, llm_client, redis_client)

    if grounding.has_ungrounded_citations:
        invalid_pages = {p for c in grounding.invalid_citations for p in c.page_numbers}
        response_text = strip_ungrounded_citations(response_text, invalid_pages)
        response_text += (
            "\n\nNote: Some citations were removed because they referenced pages not found in the provided excerpts."
        )

    citations = extract_citations(response_text, chunks)
    _lower = response_text.lower()
    insufficient = any(
        phrase in _lower
        for phrase in [
            "don't have enough information",
            "not enough information",
            "insufficient information in the provided",
            "insufficient evidence in the textbook",
            "i cannot find enough information",
            "the textbook does not cover",
        ]
    )

    retrieval_scores = [RetrievalScore(chunk_id=c.chunk_id, rrf_score=c.rrf_score) for c in chunks]

    ocr_warnings: list[str] = []
    LOW_OCR = 0.6
    for c in chunks:
        if c.ocr_confidence is not None and c.ocr_confidence < LOW_OCR:
            pages_str = ", ".join(str(p) for p in c.source_pages)
            ocr_warnings.append(f"Pages {pages_str}: OCR confidence {c.ocr_confidence:.0%} — text may contain errors")

    strategy = chunks[0].retrieval_strategy if chunks else "hybrid"

    quiz_questions: list[QuizQuestion] | None = None
    if mode == "quiz":
        quiz_questions = _parse_quiz(response_text)
        intro_match = re.match(r"(.*?)(?=Q\d+:)", response_text, re.DOTALL)
        intro = (intro_match.group(1).strip() if intro_match else "") or "Here's a quiz on this material."
        parsed = {"answer": intro, "explanation": [], "example": None, "follow_up": None}
    else:
        parsed = _parse_structured_response(response_text)

    if insufficient:
        grounding_status = "insufficient"
    elif grounding.has_ungrounded_citations or not citations:
        # Ungrounded citations were just stripped above, or the model cited
        # nothing at all despite retrieved evidence being available -- neither
        # case is verifiably "supported" (audit: mark unsupported or uncited
        # answers as partial, not supported).
        grounding_status = "partial"
    else:
        grounding_status = "supported"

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
        retrieval_strategy=strategy,
        ocr_confidence_warnings=ocr_warnings,
        claim_verifications=grounding.claim_verifications,
        quiz_questions=quiz_questions,
    )


_QUIZ_QUESTION = re.compile(
    r"Q\d+:\s*(?P<question>.*?)\n"
    r"A\)\s*(?P<a>.*?)\n"
    r"B\)\s*(?P<b>.*?)\n"
    r"C\)\s*(?P<c>.*?)\n"
    r"D\)\s*(?P<d>.*?)\n"
    r"ANSWER:\s*(?P<answer>[A-Da-d])\s*\n?"
    r"(?:EXPLANATION:\s*(?P<explanation>.*?))?(?=\nQ\d+:|\Z)",
    re.DOTALL,
)


def _parse_quiz(text: str) -> list[QuizQuestion]:
    """Turns QUIZ_PROMPT's "Q1: ... A) ... ANSWER: B" text into structured
    questions the frontend can render as an interactive quiz. Best-effort: a
    model that drifts from the requested format yields fewer (or zero)
    questions rather than a parse error -- same tradeoff as the ## section
    headers below."""
    questions = []
    for match in _QUIZ_QUESTION.finditer(text):
        options = {letter: match.group(letter).strip() for letter in ("a", "b", "c", "d")}
        answer_letter = match.group("answer").lower()
        question_text = match.group("question")
        pages = [int(p) for p in re.findall(r"\[Page\s+(\d+)\]", question_text)]
        questions.append(
            QuizQuestion(
                question=re.sub(r"\[Page\s+\d+\]", "", question_text).strip(),
                options=[options["a"], options["b"], options["c"], options["d"]],
                correct_answer=options.get(answer_letter, ""),
                explanation=(match.group("explanation") or "").strip(),
                page_references=pages,
            )
        )
    return questions


def _parse_structured_response(text: str) -> dict:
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
        sections["explanation"] = [re.sub(r"^\s*[-•*]\s+", "", ln).strip() for ln in lines if ln.strip()]

    if example_match:
        sections["example"] = example_match.group(1).strip() or None

    if follow_up_match:
        sections["follow_up"] = follow_up_match.group(1).strip() or None

    return sections
