import logging
from uuid import UUID

import asyncpg

from src.models.chunk import Chunk

logger = logging.getLogger(__name__)

INSERT_BATCH_SIZE = 100


async def _ensure_ivfflat_index(conn: asyncpg.Connection) -> None:
    exists = await conn.fetchval(
        "SELECT 1 FROM pg_indexes WHERE indexname = 'idx_chunks_embedding'"
    )
    if exists:
        return
    count = await conn.fetchval("SELECT count(*) FROM chunks")
    if count == 0:
        return
    logger.info("Building ivfflat index on %d chunks", count)
    await conn.execute(
        "CREATE INDEX idx_chunks_embedding "
        "ON chunks USING ivfflat (embedding vector_cosine_ops) "
        "WITH (lists = 100)"
    )


async def index_chunks(chunks: list[Chunk], pool: asyncpg.Pool) -> int:
    if not chunks:
        return 0

    document_id = chunks[0].document_id

    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "DELETE FROM chunks WHERE document_id = $1", document_id
            )

            inserted = 0
            for i in range(0, len(chunks), INSERT_BATCH_SIZE):
                batch = chunks[i : i + INSERT_BATCH_SIZE]
                for chunk in batch:
                    await conn.execute(
                        """
                        INSERT INTO chunks (
                            chunk_id, document_id, content, token_count,
                            embedding, source_pages, source_block_ids,
                            parent_heading, chunk_index
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                        ON CONFLICT (chunk_id) DO NOTHING
                        """,
                        chunk.chunk_id,
                        chunk.document_id,
                        chunk.content,
                        chunk.token_count,
                        str(chunk.embedding) if chunk.embedding else None,
                        chunk.source_pages,
                        chunk.source_block_ids,
                        chunk.parent_heading,
                        chunk.chunk_index,
                    )
                    inserted += 1

            await _ensure_ivfflat_index(conn)

    logger.info(
        "Indexed %d chunks for document %s", inserted, document_id
    )
    return inserted


async def delete_document_chunks(
    document_id: UUID, pool: asyncpg.Pool
) -> int:
    result = await pool.execute(
        "DELETE FROM chunks WHERE document_id = $1", document_id
    )
    count = int(result.split()[-1])
    return count
