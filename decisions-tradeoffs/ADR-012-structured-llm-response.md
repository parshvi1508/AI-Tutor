# ADR-012: Structured LLM Response Format with Section Parsing

**Status:** Accepted  
**Date:** 2026-12-18

## Context
Assessment doc §7.3 requires structured response: answer, explanation, example, citations, follow_up as separate JSON fields. We returned a single `answer` string.

## Decision
1. System prompt instructs LLM to output `## Answer`, `## Explanation`, `## Example`, `## Follow-up` sections
2. Parser (`_parse_structured_response`) extracts sections via regex
3. Fallback: if no section headers found, entire text goes to `answer` field

## Alternatives Considered
1. **JSON output format** -- LLMs unreliable at producing valid JSON, especially with citations mixed in
2. **Function calling** -- Groq's function call support varies by model, adds latency
3. **Markdown section parsing (chosen)** -- robust, natural for LLM, easy fallback

## Rationale
- LLMs naturally produce markdown headings -- high compliance rate
- Regex parsing is fast and deterministic
- Graceful degradation: unstructured response still works (goes to `answer`)
- Frontend can render each section differently (bullets for explanation, highlighted box for example)

## Consequences
- `QueryResponse` model expanded: `explanation: list[str]`, `example: str | None`, `follow_up_question: str | None`, `grounding_status: str`
- `src/tutor/responder.py` -- `_parse_structured_response()` regex parser
- `src/tutor/prompt.py` -- SYSTEM_PROMPT updated with response format instructions
- Existing tests unaffected (response model has defaults for new fields)
