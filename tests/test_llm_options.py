from src.config import settings
from src.llm import helper_call_options


def test_reasoning_models_get_low_effort_and_headroom(monkeypatch):
    monkeypatch.setattr(settings, "LLM_MODEL", "openai/gpt-oss-120b")
    options = helper_call_options(100)
    assert options["reasoning_effort"] == "low"
    assert options["max_tokens"] > 100


def test_other_models_are_not_sent_the_parameter(monkeypatch):
    monkeypatch.setattr(settings, "LLM_MODEL", "qwen2.5:1.5b")
    assert helper_call_options(100) == {"max_tokens": 100}
