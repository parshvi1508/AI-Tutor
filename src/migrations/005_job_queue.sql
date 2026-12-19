-- Duplicate detection must be scoped per owner: a global UNIQUE on
-- checksum_sha256 let one user's upload collide with (and leak the
-- document_id/status of) a different user's document with the same file
-- contents. owner_id is nullable for pre-auth legacy rows; Postgres treats
-- each NULL as distinct in a unique index, which is fine here since every
-- upload through the API always sets owner_id.
ALTER TABLE documents DROP CONSTRAINT IF EXISTS documents_checksum_sha256_key;
CREATE UNIQUE INDEX IF NOT EXISTS idx_documents_owner_checksum
    ON documents (owner_id, checksum_sha256);

-- Persistent job-queue columns. documents IS the job table (one document =
-- one processing job, no separate queue table needed): worker_id + an
-- expiring lease let any instance safely claim a job (SELECT ... FOR UPDATE
-- SKIP LOCKED) and let a crashed worker's job be reclaimed automatically once
-- its lease lapses, instead of only being recovered at the next startup.
-- attempts/max_attempts bound retries so a permanently-broken document (bad
-- PDF, repeatedly-timing-out OCR) eventually settles into 'failed' instead of
-- being retried forever.
ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS worker_id TEXT,
    ADD COLUMN IF NOT EXISTS lease_expires_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS attempts INT NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS max_attempts INT NOT NULL DEFAULT 3;

CREATE INDEX IF NOT EXISTS idx_documents_claimable
    ON documents (processing_status, lease_expires_at);

-- One-time cleanup: every row currently 'processing' predates leases (the
-- column is new, so lease_expires_at is NULL on all of them) and was left
-- stuck there by a crash under the old startup-only recovery scheme. Reset
-- them so the new poller picks them straight up. This must only run once, at
-- migration time — after this, a NULL lease on a 'processing' row never
-- recurs, so doing this unconditionally on every boot (the old behaviour)
-- would wrongly steal a job that's still legitimately in flight on another
-- live instance.
UPDATE documents SET processing_status = 'pending'
WHERE processing_status = 'processing' AND lease_expires_at IS NULL;
