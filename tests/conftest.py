import os
from pathlib import Path

import pytest

_env_file = Path(__file__).parent.parent / ".env"
if _env_file.exists():
    from dotenv import load_dotenv

    load_dotenv(_env_file, override=False)

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost:5432/test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("LLM_API_KEY", "test-key")
os.environ.setdefault("LLM_BASE_URL", "http://localhost:11434/v1")
os.environ.setdefault("PROCESS_DOCUMENT_INLINE", "true")
os.environ.setdefault("JWT_SECRET", "test-only-secret-not-for-any-real-deployment-012345")


@pytest.fixture
async def db_pool():
    import asyncpg

    from src.config import settings
    from src.db import run_migrations

    pool = await asyncpg.create_pool(settings.DATABASE_URL, min_size=1, max_size=5)
    await run_migrations(pool)
    yield pool
    await pool.execute("DELETE FROM chunks")
    await pool.execute("DELETE FROM content_blocks")
    await pool.execute("DELETE FROM pages")
    await pool.execute("DELETE FROM documents")
    await pool.execute("DELETE FROM users")
    await pool.execute("DELETE FROM institutions")
    await pool.close()


@pytest.fixture
async def redis_client():
    import redis.asyncio as aioredis

    from src.config import settings

    client = aioredis.from_url(settings.REDIS_URL)
    yield client
    await client.flushdb()
    await client.aclose()


@pytest.fixture
async def app_client(db_pool, redis_client):
    from httpx import ASGITransport, AsyncClient

    from src.api.deps import state
    from src.api.routes import app

    state.pool = db_pool
    state.redis = redis_client

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    state.pool = None
    state.redis = None
    if state.llm_client is not None:
        # state.llm_client is a process-global singleton (src/api/deps.py's
        # get_llm_client), fine in production where one event loop runs for
        # the process lifetime. pytest-asyncio gives each test its own event
        # loop, and AsyncOpenAI's httpx transport binds asyncio primitives to
        # whichever loop was active at construction — leaving it cached would
        # make the next test reuse a client bound to an already-closed loop
        # ("RuntimeError: Event loop is closed" deep inside httpx's connection
        # pool cleanup). Close and clear it so each test builds its own.
        await state.llm_client.close()
        state.llm_client = None
