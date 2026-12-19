"""Re-embed existing chunks after an embedding model change.

Usage:
    python -m src.indexing.reembed --all
    python -m src.indexing.reembed --document-id <uuid>
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from uuid import UUID

import asyncpg

from src.indexing.embedder import Embedder

logger = logging.getLogger(__name__)

BATCH_SIZE = 200


async def reembed_document(document_id: UUID, pool: asyncpg.Pool, embedder: Embedder) -> int:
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
    logger.info("Re-embedded %d chunks for document %s", updated, document_id)
    return updated


async def reembed_all(pool: asyncpg.Pool, embedder: Embedder) -> int:
    doc_rows = await pool.fetch("SELECT DISTINCT document_id FROM chunks")
    total = 0
    for row in doc_rows:
        total += await reembed_document(row["document_id"], pool, embedder)
    return total


async def _ensure_vector_index(pool: asyncpg.Pool) -> None:
    exists = await pool.fetchval("SELECT 1 FROM pg_indexes WHERE indexname = 'idx_chunks_embedding'")
    if exists:
        return
    count = await pool.fetchval("SELECT count(*) FROM chunks WHERE embedding IS NOT NULL")
    if not count:
        return
    await pool.execute(
        "CREATE INDEX idx_chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )


async def main() -> None:
    from src.db import create_pool

    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="Re-embed chunks for every document")
    group.add_argument("--document-id", type=str, help="Re-embed chunks for a single document")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)

    pool = await create_pool()
    embedder = Embedder()
    try:
        if args.all:
            total = await reembed_all(pool, embedder)
        else:
            total = await reembed_document(UUID(args.document_id), pool, embedder)
        await _ensure_vector_index(pool)
        logger.info("Done. Re-embedded %d chunks total.", total)
    finally:
        await pool.close()


if __name__ == "__main__":
    asyncio.run(main())
