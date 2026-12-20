import hashlib
import json
import logging

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

CACHE_TTL = 3600
CACHE_PREFIX = "query_cache:"


def _cache_key(document_id: str, query: str, learning_level: str = "default", mode: str = "default") -> str:
    normalized = query.strip().lower()
    h = hashlib.sha256(f"{document_id}:{learning_level}:{mode}:{normalized}".encode()).hexdigest()[:16]
    return f"{CACHE_PREFIX}{document_id}:{h}"


async def invalidate_document_cache(redis_client: aioredis.Redis, document_id: str) -> None:
    """Clears every cached answer for a document: call this whenever its
    content changes underneath those answers (deleted, or reindexed/re-OCR'd
    via a retried upload), so a stale cache entry can't outlive the chunks it
    was generated from."""
    try:
        keys = [key async for key in redis_client.scan_iter(match=f"{CACHE_PREFIX}{document_id}:*")]
        if keys:
            await redis_client.delete(*keys)
    except Exception:
        logger.warning("Cache invalidation failed for document %s", document_id, exc_info=True)


async def get_cached_response(
    redis_client: aioredis.Redis,
    document_id: str,
    query: str,
    learning_level: str = "default",
    mode: str = "default",
) -> dict | None:
    key = _cache_key(document_id, query, learning_level, mode)
    try:
        data = await redis_client.get(key)
        if data:
            logger.debug("Cache hit for query: %s", key)
            result: dict = json.loads(data)
            return result
    except Exception:
        logger.warning("Cache read failed", exc_info=True)
    return None


async def set_cached_response(
    redis_client: aioredis.Redis,
    document_id: str,
    query: str,
    response: dict,
    learning_level: str = "default",
    mode: str = "default",
) -> None:
    key = _cache_key(document_id, query, learning_level, mode)
    try:
        await redis_client.setex(key, CACHE_TTL, json.dumps(response, default=str))
    except Exception:
        logger.warning("Cache write failed", exc_info=True)
