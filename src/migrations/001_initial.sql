CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS documents (
    document_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    filename TEXT NOT NULL,
    upload_timestamp TIMESTAMPTZ DEFAULT now(),
    total_pages INT,
    processing_status TEXT DEFAULT 'pending'
        CHECK (processing_status IN ('pending', 'processing', 'completed', 'failed')),
    checksum_sha256 TEXT NOT NULL UNIQUE,
    schema_version TEXT DEFAULT '1.0.0',
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS pages (
    page_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID REFERENCES documents(document_id) ON DELETE CASCADE,
    page_number INT NOT NULL,
    raw_text TEXT NOT NULL,
    ocr_confidence FLOAT,
    ocr_engine TEXT,
    UNIQUE(document_id, page_number)
);

CREATE TABLE IF NOT EXISTS content_blocks (
    block_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    page_id UUID REFERENCES pages(page_id) ON DELETE CASCADE,
    document_id UUID REFERENCES documents(document_id) ON DELETE CASCADE,
    block_type TEXT NOT NULL,
    content TEXT NOT NULL,
    page_number INT NOT NULL,
    sequence_order INT NOT NULL,
    parent_heading TEXT,
    confidence FLOAT
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID REFERENCES documents(document_id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    token_count INT NOT NULL,
    embedding vector(384),
    source_pages INT[] NOT NULL,
    source_block_ids UUID[] NOT NULL,
    parent_heading TEXT,
    chunk_index INT NOT NULL,
    tsvector_content tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
);

CREATE INDEX IF NOT EXISTS idx_chunks_tsvector ON chunks USING gin (tsvector_content);
CREATE INDEX IF NOT EXISTS idx_chunks_document ON chunks (document_id);
CREATE INDEX IF NOT EXISTS idx_content_blocks_document ON content_blocks (document_id);
