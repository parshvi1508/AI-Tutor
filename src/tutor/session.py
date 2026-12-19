import json
import logging
from uuid import UUID

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

SESSION_PREFIX = "session:"
SESSION_TTL = 7200
MAX_HISTORY = 10


def _session_key(user_id: UUID, document_id: UUID, session_id: str) -> str:
    # Scoped by user + document + the client-supplied session_id: a session_id
    # alone is client-chosen and not guaranteed unique or secret, so keying
    # only on it would let one user read or append to another user's
    # conversation by guessing or reusing their session_id.
    return f"{SESSION_PREFIX}{user_id}:{document_id}:{session_id}"


async def get_session_history(
    redis_client: aioredis.Redis,
    user_id: UUID,
    document_id: UUID,
    session_id: str,
) -> list[dict[str, str]]:
    key = _session_key(user_id, document_id, session_id)
    try:
        data = await redis_client.lrange(key, 0, MAX_HISTORY * 2 - 1)
        messages: list[dict[str, str]] = []
        for item in data:
            messages.append(json.loads(item))
        return messages
    except Exception:
        logger.warning("Session read failed", exc_info=True)
        return []


async def invalidate_document_sessions(redis_client: aioredis.Redis, document_id: UUID) -> None:
    """Clears conversation history for every user/session on a document, so
    deleting it also removes that history rather than leaving it to expire
    on its own after SESSION_TTL."""
    try:
        pattern = f"{SESSION_PREFIX}*:{document_id}:*"
        keys = [key async for key in redis_client.scan_iter(match=pattern)]
        if keys:
            await redis_client.delete(*keys)
    except Exception:
        logger.warning("Session invalidation failed for document %s", document_id, exc_info=True)


async def store_exchange(
    redis_client: aioredis.Redis,
    user_id: UUID,
    document_id: UUID,
    session_id: str,
    question: str,
    answer: str,
) -> None:
    key = _session_key(user_id, document_id, session_id)
    try:
        pipe = redis_client.pipeline()
        pipe.rpush(key, json.dumps({"role": "user", "content": question}))
        pipe.rpush(key, json.dumps({"role": "assistant", "content": answer}))
        pipe.ltrim(key, -(MAX_HISTORY * 2), -1)
        pipe.expire(key, SESSION_TTL)
        await pipe.execute()
    except Exception:
        logger.warning("Session write failed", exc_info=True)
