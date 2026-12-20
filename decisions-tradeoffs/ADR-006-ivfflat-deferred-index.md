# ADR-006: Deferred ivfflat Index Creation

## Status
Superseded by ADR-007 (HNSW replaces IVFFlat)

## Context
Spec 01 defines `CREATE INDEX idx_chunks_embedding ON chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100)`. ivfflat requires training data (existing rows) to build the index. Running this in the initial migration on an empty table fails or produces a useless index.

## Decision
Split into two migrations. Migration 001 creates tables and GIN/B-tree indexes. Migration 002 conditionally creates the ivfflat index only when the chunks table has rows. The indexer module will also call `CREATE INDEX IF NOT EXISTS` after bulk inserts.

## Alternatives Considered
- **Create index in migration regardless**: Would succeed but produce zero-quality index with no training data. Requires manual REINDEX after first document.
- **Use HNSW instead of ivfflat**: HNSW supports incremental inserts without rebuild, but uses more memory and pgvector HNSW is slower to build. ivfflat is sufficient for <100k vectors per ADR-003.
- **Skip index entirely, create on first query**: Riskier; first query after bulk insert would be slow without index.

## Consequences
- **Positive**: Index is built with real training data, producing better recall. Migration is safe to re-run.
- **Negative**: First set of queries before index exists will use sequential scan. Small overhead for conditional check.
- **Risk**: If migration 002 runs before any documents ingested, index won't be created.
- **Mitigation**: Indexer module creates the index after bulk chunk insertion. Migration 002 is a fallback for manual re-runs.
