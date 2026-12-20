"""Request options for small helper calls (query rewriting and expansion)."""

from typing import Any

from src.config import settings

REASONING_HEADROOM_TOKENS = 200


def helper_call_options(max_tokens: int) -> dict[str, Any]:
    """Helper calls run before the student sees anything, so they must be quick.

    gpt-oss models reason before answering and that counts against max_tokens:
    at the default effort a 100-token rewrite took 3.5s and nearly ran out of
    budget, against 0.4s at low effort. Other models may reject the parameter.
    """
    if "gpt-oss" not in settings.LLM_MODEL:
        return {"max_tokens": max_tokens}
    return {"max_tokens": max_tokens + REASONING_HEADROOM_TOKENS, "reasoning_effort": "low"}
