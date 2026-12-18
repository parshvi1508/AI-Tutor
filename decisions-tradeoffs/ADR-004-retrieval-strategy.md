# ADR-004: Retrieval Strategy

## Status
Accepted

## Context
Need to retrieve relevant textbook chunks for student queries. Semantic search alone misses keyword/exact-term queries. Keyword search alone misses paraphrased concepts.

## Decision
Hybrid retrieval: parallel semantic search (pgvector cosine), keyword search (pg tsvector ts_rank), merged via Reciprocal Rank Fusion (RRF, k=60). No external reranker model.

## Alternatives Considered
- **Semantic only**: Misses "What is on page 42?" type queries. Misses exact term lookups like "define photosynthesis".
- **Keyword only**: Misses paraphrased queries. "Explain how plants make food" won't match "photosynthesis".
- **Cross-encoder reranker**: Best accuracy, but adds another model to load. Too slow on CPU for real-time (100-500ms per query just for reranking).
- **Learned sparse retrieval (SPLADE)**: Good hybrid, but adds model complexity and another dependency.

## Consequences
- **Positive**: RRF is parameter-free (no weights to tune). Both search types run as SQL queries in same DB. No additional models or services. Handles both exact and semantic queries.
- **Negative**: RRF is a simple fusion. Cross-encoder would produce better rankings. Two SQL queries per request (parallel, so latency = max of both, not sum).
- **Risk**: RRF ranking may not be optimal for all query types.
- **Mitigation**: Can add cross-encoder reranker later as optional post-processing step without changing retrieval pipeline. RRF k=60 is the standard default, robust across datasets.
