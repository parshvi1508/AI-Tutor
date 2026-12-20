import logging
from pathlib import Path
from uuid import UUID

import asyncpg

from src.config import settings

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


async def create_pool(dsn: str | None = None) -> asyncpg.Pool:
    # statement_cache_size=0: required when DATABASE_URL points at pgBouncer in
    # transaction pooling mode, where each query can land on a different backend
    # connection and asyncpg's prepared-statement cache would go stale.
    kwargs: dict = {"min_size": 2, "max_size": 10, "statement_cache_size": 0}
    dsn = dsn or settings.DATABASE_URL
    if "sslmode=require" in dsn:
        import ssl as _ssl

        ctx = _ssl.create_default_context()
        kwargs["ssl"] = ctx
        dsn = dsn.replace("?sslmode=require", "").replace("&sslmode=require", "")
    pool = await asyncpg.create_pool(dsn, **kwargs)
    if pool is None:
        raise RuntimeError("Failed to create database connection pool")
    return pool


async def create_replica_pool() -> asyncpg.Pool | None:
    """Optional read-replica pool for query endpoints (spec 7.3). Returns None
    when DATABASE_URL_REPLICA is not configured, so callers fall back to primary."""
    if not settings.DATABASE_URL_REPLICA:
        return None
    return await create_pool(settings.DATABASE_URL_REPLICA)


async def _ensure_migrations_table(pool: asyncpg.Pool) -> None:
    await pool.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TIMESTAMPTZ DEFAULT now()
        )
    """)


async def _get_applied_migrations(pool: asyncpg.Pool) -> set[str]:
    rows = await pool.fetch("SELECT version FROM schema_migrations")
    return {row["version"] for row in rows}


_MIGRATION_LOCK_KEY = 0x61695F7475746F72  # arbitrary fixed int, "ai_tutor"-ish


async def run_migrations(pool: asyncpg.Pool) -> None:
    # A Postgres advisory lock serializes migrations across concurrent
    # gunicorn workers/instances starting at once; without it, two workers
    # racing _get_applied_migrations can both decide a migration is unapplied
    # and both try to run it.
    async with pool.acquire() as conn:
        await conn.execute("SELECT pg_advisory_lock($1)", _MIGRATION_LOCK_KEY)
        try:
            await _ensure_migrations_table(pool)
            applied = await _get_applied_migrations(pool)

            migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
            for mf in migration_files:
                version = mf.stem
                if version in applied:
                    continue
                logger.info("Applying migration: %s", version)
                sql = mf.read_text(encoding="utf-8")
                async with pool.acquire() as mconn, mconn.transaction():
                    await mconn.execute(sql)
                    await mconn.execute(
                        "INSERT INTO schema_migrations (version) VALUES ($1)",
                        version,
                    )
                logger.info("Migration applied: %s", version)
        finally:
            await conn.execute("SELECT pg_advisory_unlock($1)", _MIGRATION_LOCK_KEY)


# ── Persistent job queue ────────────────────────────────────────────────
#
# `documents` IS the job table: one document row is one processing job, so a
# separate queue table would just duplicate it. A job is claimable when it's
# freshly 'pending', or 'processing' with a lapsed lease (the worker that
# claimed it crashed or was killed without finishing). worker_id + an
# expiring lease let any number of workers/instances claim and recover jobs
# safely (FOR UPDATE SKIP LOCKED means two pollers racing never both win the
# same row); attempts/max_attempts bound retries so a job that fails
# repeatedly settles into 'failed' instead of being retried forever.

DEFAULT_LEASE_SECONDS = 600

_CLAIMABLE_WHERE = """
    attempts < max_attempts
    AND (
        processing_status = 'pending'
        OR (processing_status = 'processing' AND lease_expires_at < now())
    )
"""


async def claim_document(
    pool: asyncpg.Pool,
    document_id: UUID,
    worker_id: str,
    lease_seconds: int = DEFAULT_LEASE_SECONDS,
) -> bool:
    """Atomically claim one specific document, if it is currently claimable.

    Used right after a fresh upload (claim the row this request just
    inserted) and by inline/dev-mode processing. Returns whether the claim
    succeeded.
    """
    row = await pool.fetchrow(
        f"""
        UPDATE documents
        SET processing_status = 'processing',
            worker_id = $1,
            lease_expires_at = now() + ($2 || ' seconds')::interval,
            attempts = attempts + 1
        WHERE document_id = $3 AND ({_CLAIMABLE_WHERE})
        RETURNING document_id
        """,
        worker_id,
        str(lease_seconds),
        document_id,
    )
    return row is not None


async def claim_next_document(
    pool: asyncpg.Pool,
    worker_id: str,
    lease_seconds: int = DEFAULT_LEASE_SECONDS,
) -> UUID | None:
    """Atomically claim the oldest claimable document for the background
    poller. Returns its document_id, or None if nothing is claimable."""
    row = await pool.fetchrow(
        f"""
        WITH next_job AS (
            SELECT document_id FROM documents
            WHERE {_CLAIMABLE_WHERE}
            ORDER BY upload_timestamp ASC
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        UPDATE documents d
        SET processing_status = 'processing',
            worker_id = $1,
            lease_expires_at = now() + ($2 || ' seconds')::interval,
            attempts = d.attempts + 1
        FROM next_job
        WHERE d.document_id = next_job.document_id
        RETURNING d.document_id
        """,
        worker_id,
        str(lease_seconds),
    )
    return row["document_id"] if row else None


async def heartbeat_document(
    pool: asyncpg.Pool,
    document_id: UUID,
    worker_id: str,
    lease_seconds: int = DEFAULT_LEASE_SECONDS,
) -> None:
    """Extend a held lease while processing is still actively under way, so
    the poller doesn't mistake a long-running job for an abandoned one."""
    await pool.execute(
        """
        UPDATE documents SET lease_expires_at = now() + ($1 || ' seconds')::interval
        WHERE document_id = $2 AND worker_id = $3 AND processing_status = 'processing'
        """,
        str(lease_seconds),
        document_id,
        worker_id,
    )


async def complete_document(pool: asyncpg.Pool, document_id: UUID) -> None:
    await pool.execute(
        """
        UPDATE documents
        SET processing_status = 'completed', error_message = NULL, worker_id = NULL, lease_expires_at = NULL
        WHERE document_id = $1
        """,
        document_id,
    )


async def fail_document(pool: asyncpg.Pool, document_id: UUID, error: str, *, permanent: bool = False) -> None:
    """Mark a job failed. Unless `permanent` (an unrecoverable condition,
    e.g. the source PDF is gone) or retries are exhausted, leaves it as
    'pending' so the poller retries it on a later pass."""
    row = await pool.fetchrow("SELECT attempts, max_attempts FROM documents WHERE document_id = $1", document_id)
    exhausted = permanent or row is None or row["attempts"] >= row["max_attempts"]
    next_status = "failed" if exhausted else "pending"
    await pool.execute(
        """
        UPDATE documents
        SET processing_status = $1, error_message = $2, worker_id = NULL, lease_expires_at = NULL
        WHERE document_id = $3
        """,
        next_status,
        error[:500],
        document_id,
    )
