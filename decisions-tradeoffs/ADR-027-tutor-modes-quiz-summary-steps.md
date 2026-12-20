# ADR-027: Multi-mode tutoring — quiz, summary, and step-by-step generation

## Status
Accepted.

## Context
The tutor only supported free-form Q&A. The technical documentation requires
quiz generation, chapter summarization, and step-by-step guided learning as
distinct interaction modes, all grounded in textbook content.

## Decision
Add a `mode` parameter to the query pipeline:
- `"answer"` (default): existing Q&A behavior.
- `"quiz"`: generates 3-5 multiple-choice questions from retrieved passages.
- `"summary"`: generates a structured summary with key points and takeaways.
- `"step_by_step"`: generates sequential learning steps building from
  fundamentals to the queried concept.

Implementation:
- `QueryRequest.mode`: optional literal union, defaults to `"answer"`.
- `MODE_PROMPTS` dict in `prompt.py` maps each mode to its system prompt
  template. `build_prompt()` selects the template based on mode.
- `generate_response()` and `finalize_response()` pass mode through the
  pipeline.
- Both JSON and SSE done use the same QueryResponse envelope with a mode
  discriminator. Keep answer text for existing clients. Add quiz_questions,
  summary and key_points, or topic, prerequisites and steps for mode-aware clients.
- Withhold quiz draft tokens. Send validated four-option questions and
  referenced explanations in the final event. Grading is local practice.
  The client receives the key and cannot enforce exam security.

All modes use the same retrieval pipeline and grounding checks. The LLM
(Groq Llama 3.3 70B) generates structured output per the mode's prompt.

## Alternatives considered
1. **Separate endpoints per mode**: Duplicates retrieval/grounding setup.
   Single endpoint with mode parameter is cleaner. Rejected.
2. **Client-side prompt engineering**: Moves domain logic to frontend, breaks
   grounding guarantees. Rejected.
3. **Fine-tuned models per mode**: Prohibited by project constraints (no
   custom training). Rejected.

## Consequences
- One new field on the request; existing clients unaffected (mode defaults
  to "answer").
- Quiz/summary/step-by-step quality depends on LLM instruction-following;
  grounding still validates against retrieved evidence.
- Frontend needs UI for mode selection and mode-specific response rendering.
