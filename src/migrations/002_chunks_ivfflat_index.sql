-- Use HNSW instead of ivfflat: works on empty tables, no training data needed.
-- HNSW is also faster at query time for typical dataset sizes (<1M rows).
-- Safe to re-run: IF NOT EXISTS guard.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_indexes WHERE indexname = 'idx_chunks_embedding'
    ) THEN
        CREATE INDEX idx_chunks_embedding
            ON chunks USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64);
    END IF;
END $$;
