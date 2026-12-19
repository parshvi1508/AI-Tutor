import os
from pathlib import Path

import pytest

_env_file = Path(__file__).parent.parent / ".env"
if _env_file.exists():
    from dotenv import dotenv_values

    # NOT load_dotenv(): that would set DATABASE_URL/REDIS_URL from .env
    # straight into os.environ (load_dotenv's override=False only skips a
    # key already present, and at this point neither is) -- meaning every
    # test run's fixture teardown (DELETE FROM users/documents/chunks/...,
    # redis FLUSHDB) ran against this project's real Neon database and real
    # Upstash Redis instance, not a test one. DATABASE_URL/REDIS_URL are
    # deliberately never taken from .env here; everything else (e.g.
    # LLM_API_KEY, needed by tests/test_e2e_pipeline.py for a real Groq
    # call) still loads normally.
    for _key, _value in dotenv_values(_env_file).items():
        if _key in ("DATABASE_URL", "REDIS_URL") or _value is None:
            continue
        os.environ.setdefault(_key, _value)

# TEST_DATABASE_URL/TEST_REDIS_URL must point at instances dedicated to
# tests (e.g. a separate Neon branch, a local/Docker Postgres and Redis) --
# never set these to the app's own DATABASE_URL/REDIS_URL. Left unset, tests
# fail loudly on a connection error instead of silently running destructive
# cleanup against production data.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql://test:test@localhost:5432/test")
os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/1")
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
