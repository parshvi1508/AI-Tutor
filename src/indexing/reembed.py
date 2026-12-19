"""Re-embed existing chunks after an embedding model change.

Usage:
    python -m src.indexing.reembed --all
    python -m src.indexing.reembed --document-id <uuid>
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from typing import TYPE_CHECKING
from uuid import UUID

import asyncpg

from src.indexing.embedder import Embedder

if TYPE_CHECKING:
    import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

BATCH_SIZE = 200


async def reembed_document(
    document_id: UUID,
    pool: asyncpg.Pool,
    embedder: Embedder,
    redis_client: aioredis.Redis | None = None,
) -> int:
    rows = await pool.fetch(
        "SELECT chunk_id, content FROM chunks WHERE document_id = $1 ORDER BY chunk_index",
        document_id,
    )
    if not rows:
        return 0

    updated = 0
    for i in range(0, len(rows), BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        texts = [r["content"] for r in batch]
        embeddings = await embedder.embed_texts(texts)
        async with pool.acquire() as conn, conn.transaction():
            for row, embedding in zip(batch, embeddings, strict=True):
                await conn.execute(
                    "UPDATE chunks SET embedding = $1 WHERE chunk_id = $2",
                    str(embedding),
                    row["chunk_id"],
                )
                updated += 1

    if redis_client is not None:
        # New embeddings can rank retrieval differently, so an answer
        # cached under the old embeddings can no longer be trusted as what
        # today's retrieval would produce.
        from src.tutor.cache import invalidate_document_cache

        await invalidate_document_cache(redis_client, str(document_id))

    logger.info("Re-embedded %d chunks for document %s", updated, document_id)
    return updated


async def reembed_all(pool: asyncpg.Pool, embedder: Embedder, redis_client: aioredis.Redis | None = None) -> int:
    doc_rows = await pool.fetch("SELECT DISTINCT document_id FROM chunks")
    total = 0
    for row in doc_rows:
        total += await reembed_document(row["document_id"], pool, embedder, redis_client)
    return total


async def main() -> None:
    import redis.asyncio as aioredis

    from src.config import settings
    from src.db import create_pool, run_migrations

    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="Re-embed chunks for every document")
    group.add_argument("--document-id", type=str, help="Re-embed chunks for a single document")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)

    pool = await create_pool()
    embedder = Embedder()
    redis_client = aioredis.from_url(settings.REDIS_URL)
    try:
        # Ensures idx_chunks_embedding (migration 006) exists when this CLI
        # is run standalone, without relying on the API process having
        # started first. Vector index management lives in migrations only,
        # not in ad-hoc runtime CREATE INDEX calls.
        await run_migrations(pool)
        if args.all:
            total = await reembed_all(pool, embedder, redis_client)
        else:
            total = await reembed_document(UUID(args.document_id), pool, embedder, redis_client)
        logger.info("Done. Re-embedded %d chunks total.", total)
    finally:
        await pool.close()
        await redis_client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
