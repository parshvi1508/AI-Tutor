# ADR-015: Redis Query Caching with Session Bypass

**Status:** Accepted  
**Date:** 2026-12-18

## Context
Identical queries to same document produce same results (deterministic retrieval, low-temperature LLM). Without caching, every query triggers embedding, DB search, LLM call. But conversation sessions should NOT hit cache -- follow-up questions depend on history.

## Decision
- Cache key: SHA256(document_id + normalized_query), prefix `query_cache:`
- TTL: 1 hour
- Skip cache when `session_id` is present (conversations are context-dependent)
- Store full response dict in Redis as JSON

## Rationale
- 80%+ of student queries are repeated across users ("What is photosynthesis?")
- Normalized query (lowercase, stripped) catches "What Is X?" = "what is x?"
- 1hr TTL balances freshness (document re-indexed) vs hit rate
- Session bypass ensures conversation context is always fresh

## Consequences
- `src/tutor/cache.py` -- `get_cached_response()`, `set_cached_response()`
- Routes check cache before retrieval/LLM (early return on hit)
- Cache invalidation: not implemented yet. Re-indexing a document should flush its cache keys.
- Future: add `tutor_cache_hit_total` / `tutor_cache_miss_total` Prometheus counters
