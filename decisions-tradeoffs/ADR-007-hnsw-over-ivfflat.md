# ADR-007: HNSW Vector Index Over IVFFlat

**Status:** Accepted  
**Date:** 2026-12-18

## Context
IVFFlat index requires training data (populated table) to create. Our migration runs at startup before any documents exist, so the index silently fails to build on clean installs. Queries fall back to sequential scan.

## Decision
Switch to HNSW index (`CREATE INDEX ... USING hnsw`).

## Rationale
- HNSW works on empty tables -- no training dependency
- Better query latency at our scale (<100K chunks)
- Slightly more memory than IVFFlat but negligible at our volume
- pgvector supports both; HNSW is now the recommended default

## Consequences
- Migration 002 updated to `USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)`
- No re-indexing needed -- works immediately on empty table
- Slower index build time than IVFFlat at >1M rows (not our concern)
