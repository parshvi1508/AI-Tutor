import pytest


@pytest.mark.asyncio
async def test_session_history_empty(redis_client):
    from src.tutor.session import get_session_history

    history = await get_session_history(redis_client, "nonexistent-session")
    assert history == []


@pytest.mark.asyncio
async def test_session_store_and_retrieve(redis_client):
    from src.tutor.session import get_session_history, store_exchange

    sid = "test-session-1"
    await store_exchange(redis_client, sid, "What is DNA?", "DNA is a molecule...")
    await store_exchange(redis_client, sid, "How does it replicate?", "Through semiconservative replication...")

    history = await get_session_history(redis_client, sid)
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
        await store_exchange(redis_client, sid, f"Q{i}", f"A{i}")

    history = await get_session_history(redis_client, sid)
    assert len(history) <= MAX_HISTORY * 2


@pytest.mark.asyncio
async def test_session_isolation(redis_client):
    from src.tutor.session import get_session_history, store_exchange

    await store_exchange(redis_client, "session-a", "Q-A", "A-A")
    await store_exchange(redis_client, "session-b", "Q-B", "A-B")

    ha = await get_session_history(redis_client, "session-a")
    hb = await get_session_history(redis_client, "session-b")

    assert ha[0]["content"] == "Q-A"
    assert hb[0]["content"] == "Q-B"
