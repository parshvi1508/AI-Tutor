# ADR-017: MiniLM-L6-v2 Embedding Model -- Latency Over Quality Tradeoff

**Status:** Superseded by ADR-020 (upgraded to e5-base-v2 768d)  
**Date:** 2026-12-18

## Context
Need embedding model for semantic search. Tradeoff between retrieval quality and inference latency.

## Decision
Use `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions, 22M parameters).

## Alternatives Considered
| Model | Dims | Params | Latency (CPU) | Quality |
|-------|------|--------|---------------|---------|
| all-MiniLM-L6-v2 (chosen) | 384 | 22M | ~5ms/query | Good |
| e5-base-v2 | 768 | 110M | ~15ms/query | Better |
| e5-large-v2 | 1024 | 335M | ~40ms/query | Best |
| BGE-large-en | 1024 | 335M | ~40ms/query | Best |

## Rationale
- 5ms embedding latency = real-time queries even without cache
- 384d vectors = smaller pgvector index, faster ANN search
- Good enough for textbook content (clear, well-structured prose)
- Assessment demo values responsiveness over marginal quality gains
- Upgrade path: change `EMBEDDING_MODEL` env var, re-embed existing chunks

## Consequences
- `src/indexing/embedder.py` -- hardcoded model name (should be configurable)
- pgvector column: `embedding vector(384)` in migration
- Upgrade requires: alter vector column dimension, re-embed all chunks
- V2 spec plans e5-base-v2 upgrade in Phase 3
