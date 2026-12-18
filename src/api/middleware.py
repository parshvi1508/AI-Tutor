import logging
import time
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
    current = await redis_client.get(key)
    if current is not None and int(current) >= limit:
        ttl = await redis_client.ttl(key)
        return False, max(ttl, 1)

    pipe = redis_client.pipeline()
    pipe.incr(key)
    pipe.expire(key, window)
    await pipe.execute()
    return True, 0


def rate_limit_key(request: Request, endpoint: str) -> str:
    client_ip = request.client.host if request.client else "unknown"
    return f"rate_limit:{endpoint}:{client_ip}"
