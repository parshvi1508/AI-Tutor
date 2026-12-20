# ADR-025: Adaptive retrieval strategy selection and OCR uncertainty propagation

## Status
Accepted.

## Context
The retrieval pipeline used a fixed hybrid strategy (semantic + keyword + RRF)
for every query. Complex questions needing multi-hop reasoning or vague
queries benefiting from HyDE expansion used the same path. OCR confidence
scores were stored per-page but never surfaced to users, so low-confidence
passages could be cited without warning.

## Decision

### Adaptive retrieval
Tag each retrieval result with the strategy that produced it:
- `"multi_hop"`: query was split into sub-queries (detected by existing
  multi-hop logic in `retrieve_for_query`).
- `"hyde"`: HyDE expansion was used (hypothetical document embedding).
- `"hybrid"`: standard semantic + keyword + RRF.

The strategy tag is returned in `QueryResponse.retrieval_strategy` so the
frontend can display it in the XAI panel.

### OCR uncertainty propagation
JOIN the `pages` table in both `_semantic_search` and `_keyword_search` SQL
queries to pull `MIN(ocr_confidence)` across a chunk's source pages. This
confidence flows into `RetrievalResult.ocr_confidence`, then into
`QueryResponse.ocr_confidence_warnings` as a list of human-readable strings
for affected pages. Both searches also return the exact page numbers below
LOW_CONFIDENCE_OCR_THRESHOLD (default 0.6), matching the processing status
endpoint. A chunk minimum cannot identify which page needs review. Missing
measurements never generate warnings.

## Alternatives considered
1. **ML-based strategy selector**: Requires training data. Deferred per
   project constraints (no custom training).
2. **Suppress low-confidence chunks entirely**: Loses potentially correct
   content. Warning is less destructive.
3. **Per-character OCR confidence**: Surya provides page-level confidence
   only. Would require a different OCR engine.

## Consequences
- Retrieval SQL adds one JOIN per query (negligible cost on indexed tables).
- Users see which retrieval strategy was used and which passages have OCR
  quality concerns.
- No change to retrieval ranking logic; strategy is observational metadata.
