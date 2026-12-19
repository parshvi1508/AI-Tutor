import logging
from pathlib import Path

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


async def reset_stale_processing(pool: asyncpg.Pool) -> list[dict]:
    """Reset documents stuck in 'processing' state (crash recovery per ADR-005).

    Only resets the row; the caller is responsible for actually requeuing the
    work (see recover_pending_documents), since this function has no access
    to the original PDF.
    """
    rows = await pool.fetch("""
        UPDATE documents SET processing_status = 'pending'
        WHERE processing_status = 'processing'
        RETURNING document_id, filename
    """)
    if rows:
        logger.warning("Reset %d stale processing documents to pending", len(rows))
    return [{"document_id": r["document_id"], "filename": r["filename"]} for r in rows]


async def recover_pending_documents(pool: asyncpg.Pool) -> list[dict]:
    """Find documents left in 'pending' at startup (freshly reset by
    reset_stale_processing, or never scheduled before a crash) and return the
    ones whose preserved PDF still exists on disk, so the caller can
    re-schedule processing. Any pending document whose PDF is gone is marked
    'failed' here instead of being silently abandoned forever."""
    from pathlib import Path

    from src.config import settings

    rows = await pool.fetch("""
        SELECT document_id, filename FROM documents
        WHERE processing_status = 'pending'
        ORDER BY upload_timestamp ASC
    """)

    recoverable: list[dict] = []
    for row in rows:
        pdf_path = Path(settings.PDF_STORAGE_DIR) / f"{row['document_id']}.pdf"
        if pdf_path.is_file():
            recoverable.append({"document_id": row["document_id"], "pdf_path": pdf_path})
        else:
            await pool.execute(
                """
                UPDATE documents SET processing_status = 'failed',
                       error_message = 'Original PDF unavailable after restart; please re-upload'
                WHERE document_id = $1
                """,
                row["document_id"],
            )
    if recoverable:
        logger.warning("Recovering %d pending documents from disk", len(recoverable))
    return recoverable
