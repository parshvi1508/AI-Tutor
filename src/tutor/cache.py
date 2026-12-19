import hashlib
import json
import logging

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

CACHE_TTL = 3600
CACHE_PREFIX = "query_cache:"


def _cache_key(document_id: str, query: str) -> str:
    normalized = query.strip().lower()
    h = hashlib.sha256(f"{document_id}:{normalized}".encode()).hexdigest()[:16]
    return f"{CACHE_PREFIX}{h}"


async def get_cached_response(
    redis_client: aioredis.Redis,
    document_id: str,
    query: str,
) -> dict | None:
    key = _cache_key(document_id, query)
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
) -> None:
    key = _cache_key(document_id, query)
    try:
        await redis_client.setex(key, CACHE_TTL, json.dumps(response, default=str))
    except Exception:
        logger.warning("Cache write failed", exc_info=True)
