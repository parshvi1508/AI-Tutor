import logging
from uuid import uuid4

import redis.asyncio as aioredis
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        try:
            return await call_next(request)
        except Exception:
            req_id = getattr(request.state, "request_id", "unknown")
            logger.exception("Unhandled error [req=%s]", req_id)
            return Response(
                content='{"error":"internal_error","message":"An unexpected error occurred"}',
                status_code=500,
                media_type="application/json",
            )


async def check_rate_limit(
    redis_client: aioredis.Redis,
    key: str,
    limit: int,
    window: int = 60,
) -> tuple[bool, int]:
    # Increment first, decide after: a separate GET-then-INCR (the previous
    # shape) lets N concurrent requests all read a count under the limit
    # before any of them increments, so a burst can sail straight past it.
    # INCR itself is atomic on the Redis server regardless of how many
    # clients call it concurrently, so checking its returned value is race-free.
    pipe = redis_client.pipeline()
    pipe.incr(key)
    pipe.ttl(key)
    count, ttl = await pipe.execute()

    if ttl < 0:
        # First increment for this window (no TTL set yet).
        await redis_client.expire(key, window)
        ttl = window

    if count > limit:
        return False, max(ttl, 1)
    return True, 0


def rate_limit_key(request: Request, endpoint: str) -> str:
    client_ip = request.client.host if request.client else "unknown"
    return f"rate_limit:{endpoint}:{client_ip}"
