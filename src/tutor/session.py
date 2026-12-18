import json
import logging

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

SESSION_PREFIX = "session:"
SESSION_TTL = 7200
MAX_HISTORY = 10


async def get_session_history(
    redis_client: aioredis.Redis,
    session_id: str,
) -> list[dict[str, str]]:
    key = f"{SESSION_PREFIX}{session_id}"
    try:
        data = await redis_client.lrange(key, 0, MAX_HISTORY * 2 - 1)
        messages: list[dict[str, str]] = []
        for item in data:
            messages.append(json.loads(item))
        return messages
    except Exception:
        logger.warning("Session read failed", exc_info=True)
        return []


async def store_exchange(
    redis_client: aioredis.Redis,
    session_id: str,
    question: str,
    answer: str,
) -> None:
    key = f"{SESSION_PREFIX}{session_id}"
    try:
        pipe = redis_client.pipeline()
        pipe.rpush(key, json.dumps({"role": "user", "content": question}))
        pipe.rpush(key, json.dumps({"role": "assistant", "content": answer}))
        pipe.ltrim(key, -(MAX_HISTORY * 2), -1)
        pipe.expire(key, SESSION_TTL)
        await pipe.execute()
    except Exception:
        logger.warning("Session write failed", exc_info=True)
