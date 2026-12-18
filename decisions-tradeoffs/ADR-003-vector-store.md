# ADR-003: Vector Store Selection

## Status
Accepted

## Context
Need vector storage for semantic search. Also need keyword search (tsvector) and document metadata storage. Want minimal service count.

## Decision
pgvector extension in PostgreSQL 16. Same database for vectors, metadata, and full-text search. No separate vector database.

## Alternatives Considered
- **ChromaDB**: Simple, in-process, good for prototypes. But: no concurrent access from multiple workers, data loss on restart unless persisted explicitly, not production-grade.
- **Qdrant**: Better search features (filtering, payload indexing), but adds another service to deploy and manage. Overkill for single-student textbook scale.
- **Pinecone**: Managed, scalable, but paid. Assessment requires free compute.
- **FAISS**: In-process, fast, but no persistence built-in. Not a database.

## Consequences
- **Positive**: One database for everything. Same connection pool, same transactions, same backup. pgvector ivfflat index good enough for < 100k vectors. Full-text search via tsvector in same DB.
- **Negative**: pgvector ivfflat is slower than HNSW for large datasets. Need to build index after inserting vectors (not incremental). Limited filtering compared to Qdrant.
- **Risk**: Scale beyond 100k vectors degrades ivfflat performance.
- **Mitigation**: Assessment is single-student, single-textbook. 500 pages = ~2000 chunks = well under 100k. Can switch to HNSW index type if needed (pgvector supports it). Index rebuild after bulk insert, not per-chunk.
