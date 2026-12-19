from uuid import uuid4

import pytest

USER_A = uuid4()
USER_B = uuid4()
DOC = uuid4()


@pytest.mark.asyncio
async def test_session_history_empty(redis_client):
    from src.tutor.session import get_session_history

    history = await get_session_history(redis_client, USER_A, DOC, "nonexistent-session")
    assert history == []


@pytest.mark.asyncio
async def test_session_store_and_retrieve(redis_client):
    from src.tutor.session import get_session_history, store_exchange

    sid = "test-session-1"
    await store_exchange(redis_client, USER_A, DOC, sid, "What is DNA?", "DNA is a molecule...")
    await store_exchange(
        redis_client, USER_A, DOC, sid, "How does it replicate?", "Through semiconservative replication..."
    )

    history = await get_session_history(redis_client, USER_A, DOC, sid)
    assert len(history) == 4
    assert history[0]["role"] == "user"
    assert history[0]["content"] == "What is DNA?"
    assert history[1]["role"] == "assistant"
    assert history[1]["content"] == "DNA is a molecule..."
    assert history[2]["role"] == "user"
    assert history[3]["role"] == "assistant"


@pytest.mark.asyncio
async def test_session_max_history(redis_client):
    from src.tutor.session import MAX_HISTORY, get_session_history, store_exchange

    sid = "test-session-overflow"
    for i in range(MAX_HISTORY + 5):
        await store_exchange(redis_client, USER_A, DOC, sid, f"Q{i}", f"A{i}")

    history = await get_session_history(redis_client, USER_A, DOC, sid)
    assert len(history) <= MAX_HISTORY * 2


@pytest.mark.asyncio
async def test_session_isolation(redis_client):
    from src.tutor.session import get_session_history, store_exchange

    await store_exchange(redis_client, USER_A, DOC, "session-a", "Q-A", "A-A")
    await store_exchange(redis_client, USER_A, DOC, "session-b", "Q-B", "A-B")

    ha = await get_session_history(redis_client, USER_A, DOC, "session-a")
    hb = await get_session_history(redis_client, USER_A, DOC, "session-b")

    assert ha[0]["content"] == "Q-A"
    assert hb[0]["content"] == "Q-B"


@pytest.mark.asyncio
async def test_session_isolation_across_users(redis_client):
    """Same session_id string, different users: must not share history (the
    actual P0 bug — session_id alone used to be the whole Redis key)."""
    from src.tutor.session import get_session_history, store_exchange

    sid = "shared-session-id"
    await store_exchange(redis_client, USER_A, DOC, sid, "secret question from A", "answer for A")
    await store_exchange(redis_client, USER_B, DOC, sid, "question from B", "answer for B")

    history_a = await get_session_history(redis_client, USER_A, DOC, sid)
    history_b = await get_session_history(redis_client, USER_B, DOC, sid)

    assert len(history_a) == 2
    assert len(history_b) == 2
    assert history_a[0]["content"] == "secret question from A"
    assert history_b[0]["content"] == "question from B"
