-- Embedding model upgrade: all-MiniLM-L6-v2 (384d) -> intfloat/e5-base-v2 (768d).
-- Existing embeddings are produced by the old model and are not compatible with the
-- new dimensionality or vector space, so they must be cleared and re-embedded via
-- `python -m src.indexing.reembed --all` after this migration runs.
DROP INDEX IF EXISTS idx_chunks_embedding;

UPDATE chunks SET embedding = NULL;

ALTER TABLE chunks ALTER COLUMN embedding TYPE vector(768);
