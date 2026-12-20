# ADR-026: Claim-level evidence attribution and XAI inspection endpoint

## Status
Accepted.

## Context
The grounding module verified whether the LLM response was supported by
retrieved evidence, but only produced a boolean pass/fail per response. The
technical documentation requires claim-level verification: each cited claim
should be individually checked against its evidence passage, with a status
of supported/contradictory/insufficient.

## Decision

### Claim-level grounding
Extend `check_grounding()` to produce `ClaimVerification` objects, one per
citation in the LLM response. Each verification contains:
- `claim`: the text of the cited claim.
- `status`: `"supported"`, `"contradictory"`, or `"insufficient"`.
- `evidence_text`: the matched passage text.
- `page_numbers`: source pages for the evidence.
- `confidence`: float score from the grounding check.

These are returned in `QueryResponse.claim_verifications`.

### XAI inspection endpoint
Add `POST /v1/query/inspect` that returns:
- Retrieval scores (semantic, keyword, RRF-combined) per chunk.
- OCR confidence warnings for low-quality source pages.
- Claim verifications with evidence attribution.
- Source evidence passages with page references.

This endpoint reuses the same retrieval and grounding pipeline but formats
results for developer/advanced-user inspection rather than student-facing
display.

## Alternatives considered
1. **Separate XAI microservice**: Adds deployment complexity. The inspection
   endpoint is lightweight (same pipeline, different output format). Rejected
   per constraint: no additional XAI microservice.
2. **LLM-based claim extraction**: Expensive additional LLM call per query.
   Citation-based extraction is deterministic and free. Rejected.
3. **Return XAI data in every response**: Bloats normal responses. Separate
   endpoint lets clients opt in. Accepted as compromise.

## Consequences
- Grounding module does slightly more work (per-citation instead of
  per-response), but citation count is typically 3-8.
- Frontend can build an evidence-inspection panel using the XAI endpoint.
- No additional infrastructure required.
