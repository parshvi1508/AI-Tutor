# ADR-009: Conversation-Aware Retrieval via Query Rewriting

**Status:** Accepted  
**Date:** 2026-12-18

## Context
Session memory stored chat history but retrieval still used raw follow-up questions. "What about its products?" embeds poorly without context of what "its" refers to.

## Decision
Add LLM-based query rewriting step before retrieval when session history exists. Rewrites follow-up questions into standalone queries.

## Alternatives Considered
1. **Concatenate last N messages to query** -- simple but wastes embedding capacity on irrelevant tokens
2. **Embed entire conversation** -- too expensive, retrieval quality degrades with long context
3. **LLM rewrite** (chosen) -- single LLM call rewrites "What about its products?" → "What are Apple's main products?" using conversation context

## Rationale
- One extra LLM call (~200ms) per follow-up, negligible vs full generation
- Retrieval quality dramatically better for pronouns/references
- Rewritten query also used for caching key -- same standalone question hits cache

## Consequences
- `src/tutor/rewriter.py` -- `rewrite_follow_up(question, history, llm_client)`
- Only activates when `history` is non-empty (first question = no rewrite)
- Fallback: if rewrite LLM call fails, use original query
- Routes wired: rewritten query goes to `hybrid_search`, original goes to `build_prompt`
