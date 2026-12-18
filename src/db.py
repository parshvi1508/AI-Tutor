import logging
from pathlib import Path

import asyncpg

from src.config import settings

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


async def create_pool() -> asyncpg.Pool:
    kwargs: dict = {"min_size": 2, "max_size": 10}
    dsn = settings.DATABASE_URL
    if "sslmode=require" in dsn:
        import ssl as _ssl
        ctx = _ssl.create_default_context()
        kwargs["ssl"] = ctx
        dsn = dsn.replace("?sslmode=require", "").replace("&sslmode=require", "")
    pool = await asyncpg.create_pool(dsn, **kwargs)
    if pool is None:
        raise RuntimeError("Failed to create database connection pool")
    return pool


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


async def run_migrations(pool: asyncpg.Pool) -> None:
    await _ensure_migrations_table(pool)
    applied = await _get_applied_migrations(pool)

    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    for mf in migration_files:
        version = mf.stem
        if version in applied:
            continue
        logger.info("Applying migration: %s", version)
        sql = mf.read_text(encoding="utf-8")
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(sql)
                await conn.execute(
                    "INSERT INTO schema_migrations (version) VALUES ($1)",
                    version,
                )
        logger.info("Migration applied: %s", version)


async def reset_stale_processing(pool: asyncpg.Pool) -> list[dict]:
    """Reset documents stuck in 'processing' state (crash recovery per ADR-005).

    Returns list of reset document records for requeue.
    """
    rows = await pool.fetch("""
        UPDATE documents SET processing_status = 'pending'
        WHERE processing_status = 'processing'
        RETURNING document_id, filename
    """)
    if rows:
        logger.warning("Reset %d stale processing documents to pending", len(rows))
    return [{"document_id": r["document_id"], "filename": r["filename"]} for r in rows]
