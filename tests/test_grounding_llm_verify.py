"""Hybrid grounding verification: deterministic prefilters (citation
existence, negation, numeric mismatch) plus a batched LLM call for the
ambiguous remainder.

Unit tests below mock the LLM client -- no network, no API key needed.
TestLLMVerificationBenchmark at the bottom makes real Groq calls against a
small, manually labelled set and is skipped unless LLM_API_KEY is a real key
(run: pytest tests/test_grounding_llm_verify.py -v -m llm_benchmark).
"""

import json
import os
from dataclasses import dataclass
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest

from src.tutor.grounding import check_grounding


@dataclass
class FakeChunk:
    chunk_id: UUID
    content: str
    source_pages: list[int]
    rrf_score: float = 0.05


def _chunk(pages: list[int], text: str) -> FakeChunk:
    return FakeChunk(chunk_id=uuid4(), content=text, source_pages=pages)


def _llm_returning(payload: list[dict]) -> AsyncMock:
    """A fake AsyncOpenAI client whose chat.completions.create returns the
    given verdict list as the model's JSON content."""
    client = AsyncMock()
    completion = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]
    )
    client.chat.completions.create = AsyncMock(return_value=completion)
    return client


def _failing_llm() -> AsyncMock:
    client = AsyncMock()
    client.chat.completions.create = AsyncMock(side_effect=TimeoutError("provider timed out"))
    return client


class FakeRedis:
    """Minimal in-memory stand-in for aioredis.Redis's get/setex."""

    def __init__(self):
        self.store: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def setex(self, key: str, _ttl: int, value: str) -> None:
        self.store[key] = value


class TestDeterministicPrefilters:
    """These never reach the LLM -- the regressions the review flagged."""

    async def test_negated_claim_is_contradictory_without_llm(self):
        chunks = [_chunk([1], "Photosynthesis requires sunlight to produce glucose.")]
        response = "Photosynthesis does not require sunlight [Page 1]."
        llm_client = AsyncMock()
        result = await check_grounding(response, chunks, llm_client)
        assert result.claim_verifications[0].status == "contradictory"
        llm_client.chat.completions.create.assert_not_called()

    async def test_double_negation_is_not_flagged_as_mismatch(self):
        # Two negation cues in the claim cancel out (net affirmative), same
        # as the zero-cue evidence -- parity matches, so this is routed to
        # the LLM step instead of being force-contradicted by a naive
        # presence-only negation check.
        chunks = [_chunk([1], "Erosion is a common process in river deltas.")]
        response = "It is not true that erosion is not common in river deltas [Page 1]."
        llm_client = _llm_returning([{"id": 1, "verdict": "entailed"}])
        result = await check_grounding(response, chunks, llm_client)
        assert result.claim_verifications[0].status == "supported"
        llm_client.chat.completions.create.assert_called_once()

    async def test_numeric_contradiction_without_llm(self):
        chunks = [_chunk([4], "The experiment recorded a boiling point of 37 degrees.")]
        response = "The boiling point was 100 degrees [Page 4]."
        llm_client = AsyncMock()
        result = await check_grounding(response, chunks, llm_client)
        assert result.claim_verifications[0].status == "contradictory"
        llm_client.chat.completions.create.assert_not_called()

    async def test_unrelated_evidence_is_insufficient_without_llm(self):
        chunks = [_chunk([2], "The mitochondria is the powerhouse of the cell.")]
        response = "Shakespeare wrote Hamlet in the early 1600s [Page 2]."
        llm_client = AsyncMock()
        result = await check_grounding(response, chunks, llm_client)
        assert result.claim_verifications[0].status == "insufficient"
        llm_client.chat.completions.create.assert_not_called()

    async def test_invalid_page_never_calls_llm(self):
        chunks = [_chunk([1], "Some content.")]
        response = "See [Page 99] for details."
        llm_client = AsyncMock()
        result = await check_grounding(response, chunks, llm_client)
        assert result.has_ungrounded_citations
        llm_client.chat.completions.create.assert_not_called()


class TestLLMVerification:
    async def test_paraphrase_entailed_by_llm(self):
        # Low word overlap -- heuristic alone would call this "insufficient".
        chunks = [_chunk([7], "Water boils at 100 degrees Celsius at sea level.")]
        response = "H2O reaches its boiling point at sea-level pressure [Page 7]."
        llm_client = _llm_returning([{"id": 1, "verdict": "entailed"}])
        result = await check_grounding(response, chunks, llm_client)
        assert result.claim_verifications[0].status == "supported"
        llm_client.chat.completions.create.assert_called_once()

    async def test_contradicted_verdict_marks_invalid(self):
        chunks = [_chunk([3], "The mitochondria produces energy via cellular respiration.")]
        response = "Mitochondria play no role in cellular energy production [Page 3]."
        llm_client = _llm_returning([{"id": 1, "verdict": "contradicted"}])
        result = await check_grounding(response, chunks, llm_client)
        assert result.claim_verifications[0].status == "contradictory"
        assert result.has_ungrounded_citations

    async def test_neutral_verdict_is_insufficient(self):
        chunks = [_chunk([5], "Cells divide through mitosis in five distinct phases.")]
        response = "Mitosis evolved around two billion years ago [Page 5]."
        llm_client = _llm_returning([{"id": 1, "verdict": "neutral"}])
        result = await check_grounding(response, chunks, llm_client)
        assert result.claim_verifications[0].status == "insufficient"

    async def test_provider_failure_marks_unverified_not_supported(self):
        chunks = [_chunk([7], "Water boils at 100 degrees Celsius at sea level.")]
        response = "H2O reaches its boiling point at sea-level pressure [Page 7]."
        llm_client = _failing_llm()
        result = await check_grounding(response, chunks, llm_client)
        assert result.claim_verifications[0].status == "unverified"
        assert result.has_ungrounded_citations

    async def test_malformed_json_marks_unverified(self):
        chunks = [_chunk([7], "Water boils at 100 degrees Celsius at sea level.")]
        response = "H2O reaches its boiling point at sea-level pressure [Page 7]."
        client = AsyncMock()
        completion = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="not json at all"))])
        client.chat.completions.create = AsyncMock(return_value=completion)
        result = await check_grounding(response, chunks, client)
        assert result.claim_verifications[0].status == "unverified"

    async def test_no_llm_client_falls_back_to_heuristic(self):
        """llm_client=None (e.g. verification disabled) behaves exactly like
        the pre-LLM heuristic: plain word overlap against _MIN_OVERLAP.
        Claim words share exactly 1 of 5 with the evidence (overlap=0.2),
        deliberately between _NO_EVIDENCE_OVERLAP (0.1, pre-filtered before
        reaching here) and _MIN_OVERLAP (0.25, the old supported/not cutoff),
        so this exercises the heuristic-fallback branch specifically."""
        chunks = [_chunk([9], "Alpha is a letter in the Greek alphabet used in many contexts.")]
        response = "Alpha beta gamma delta epsilon [Page 9]."
        result = await check_grounding(response, chunks, llm_client=None)
        assert result.claim_verifications[0].status == "insufficient"

    async def test_multiple_ambiguous_claims_batched_into_one_llm_call(self):
        chunks = [
            _chunk([1, 2, 3], "Volcanoes, tectonic plates and ocean currents are covered in this chapter.")
        ]
        response = (
            "First claim about volcanoes [Page 1]. "
            "Second claim about tectonic plates [Page 2]. "
            "Third claim about ocean currents [Page 3]."
        )
        llm_client = _llm_returning(
            [{"id": 1, "verdict": "neutral"}, {"id": 2, "verdict": "neutral"}, {"id": 3, "verdict": "neutral"}]
        )
        result = await check_grounding(response, chunks, llm_client)
        assert llm_client.chat.completions.create.call_count == 1
        assert len(result.claim_verifications) == 3
        assert all(cv.status == "insufficient" for cv in result.claim_verifications)

    async def test_cached_verdict_skips_second_llm_call(self):
        chunks = [_chunk([7], "Water boils at 100 degrees Celsius at sea level.")]
        response = "H2O reaches its boiling point at sea-level pressure [Page 7]."
        redis_client = FakeRedis()
        llm_client = _llm_returning([{"id": 1, "verdict": "entailed"}])

        first = await check_grounding(response, chunks, llm_client, redis_client)
        assert first.claim_verifications[0].status == "supported"
        assert llm_client.chat.completions.create.call_count == 1

        second = await check_grounding(response, chunks, llm_client, redis_client)
        assert second.claim_verifications[0].status == "supported"
        assert llm_client.chat.completions.create.call_count == 1  # cache hit, no second call


class TestLLMVerificationBenchmark:
    """Benchmarks the LLM verifier against a small, manually labelled set
    before trusting it as an improvement over the pure heuristic. Needs a
    real LLM_API_KEY (same Groq key the app uses) -- skipped otherwise, same
    convention as tests/test_e2e_pipeline.py."""

    LABELLED_PAIRS = [
        # (claim, evidence, expected_verdict)
        ("The capital of France is Paris.", "Paris has been the capital of France since 987 AD.", "entailed"),
        (
            "Mitochondria do not produce ATP.",
            "Mitochondria produce ATP through oxidative phosphorylation.",
            "contradicted",
        ),
        (
            "H2O reaches its boiling point at sea-level pressure at 100C.",
            "Water boils at 100 degrees Celsius at sea level.",
            "entailed",
        ),
        ("The French Revolution began in 1789.", "Water boils at 100 degrees Celsius at sea level.", "neutral"),
        (
            "The textbook says the experiment used 50 participants.",
            "The study recruited 50 volunteers for the trial.",
            "entailed",
        ),
        (
            "Photosynthesis does not require light.",
            "Photosynthesis is the process by which plants use light to synthesize food.",
            "contradicted",
        ),
    ]

    @pytest.mark.skipif(
        os.environ.get("LLM_API_KEY", "test-key") in ("", "test-key"),
        reason="Needs a real LLM_API_KEY (Groq) to benchmark against; set LLM_API_KEY to run.",
    )
    async def test_verifier_accuracy_on_labelled_set(self):
        from src.api.deps import get_llm_client
        from src.tutor.grounding import _llm_verify_batch

        llm_client = get_llm_client()
        pairs = [(i, claim, evidence) for i, (claim, evidence, _) in enumerate(self.LABELLED_PAIRS)]
        verdicts = await _llm_verify_batch(pairs, llm_client, redis_client=None)

        correct = sum(
            1 for i, (_, _, expected) in enumerate(self.LABELLED_PAIRS) if verdicts.get(i) == expected
        )
        accuracy = correct / len(self.LABELLED_PAIRS)
        print(f"\nLLM grounding verifier accuracy: {accuracy:.0%} ({correct}/{len(self.LABELLED_PAIRS)})")
        # Not 100%: an LLM verifier is fallible too. This is a floor, not a
        # claim of correctness -- re-run and inspect mismatches before
        # tightening it or trusting the feature in production.
        assert accuracy >= 0.7, f"Verifier accuracy {accuracy:.0%} below the 70% floor; inspect mismatches"
