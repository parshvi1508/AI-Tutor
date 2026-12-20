# ADR-018: RRF Fusion Over Learned Reranking (Phase 1)

**Status:** Accepted (with upgrade path)  
**Date:** 2026-12-18

## Context
Hybrid retrieval produces two ranked lists (semantic, keyword). Need fusion strategy.

## Decision
Use Reciprocal Rank Fusion (RRF) with k=60 for Phase 1. Cross-encoder reranker planned for Phase 2.

## Alternatives Considered
1. **RRF (chosen for now)** -- zero model loading, deterministic, ~0ms
2. **Cross-encoder reranker** (ms-marco-MiniLM-L-6-v2) -- better precision, ~50ms, needs model download
3. **Cohere rerank API** -- best quality, adds external dependency, cost

## Rationale
- RRF is simple, well-studied, zero additional latency
- k=60 is standard (Microsoft Bing research paper default)
- Avoids loading another model at startup (memory budget)
- Good enough for textbook search where keyword and semantic signals correlate strongly

## Tradeoff Acknowledged
- RRF is a heuristic, not a learned ranker
- Cross-encoder would improve precision by ~10-15% on ambiguous queries
- Plan: add cross-encoder as optional reranking step after RRF (top-20 → rerank → top-K)

## Consequences
- `src/retrieval/reranker.py` -- `reciprocal_rank_fusion()` with k=60
- Future ADR will cover cross-encoder addition
- RetrievalResult carries `rrf_score` for transparency
