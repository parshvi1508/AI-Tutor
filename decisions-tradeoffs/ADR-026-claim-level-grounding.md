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
- `status`: `"supported"`, `"contradictory"`, `"insufficient"` or `"unverified"`.
- `evidence_text`: the matched passage text.
- `page_numbers`: source pages for the evidence.
- `confidence`: legacy heuristic field. Do not interpret it as a probability.

These are returned in `QueryResponse.claim_verifications`.

### Inspection of a completed answer

Freeze the ordered, budgeted passages when constructing the prompt. Use
those same passages for grounding and serialize them in QueryResponse and
the SSE done event. Each claim includes a method identifying a semantic
verdict, heuristic check, unavailable verifier or missing page. Remove only
references to absent pages. A page that exists can still contradict a claim.

Keep POST /v1/query/inspect as a separate retrieval diagnostic for older
clients. A fresh search may differ from the original prompt. The answer
panel reads only its saved snapshot and never calls this endpoint.

## Consequences

The response and browser history grow by up to one prompt context per
answer. The existing conversation cap still applies. Older answers without
snapshots display an unavailable state. No new server storage is required.
