-- Vector index management belongs in migrations only. src/indexing/indexer.py
-- and src/indexing/reembed.py each used to lazily CREATE INDEX on first use
-- (checking pg_indexes themselves, outside the migration lock): concurrent
-- uploads could race to create it at the same time (duplicate-index-name
-- error rolling back that upload's whole transaction), and the two call
-- sites disagreed with each other on index type -- ivfflat vs hnsw --
-- whichever one happened to run first. One definition, applied once, under
-- run_migrations' advisory lock, replaces both.
CREATE INDEX IF NOT EXISTS idx_chunks_embedding
    ON chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);
