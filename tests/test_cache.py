import pytest


@pytest.mark.asyncio
async def test_cache_set_and_get(redis_client):
    from src.tutor.cache import get_cached_response, set_cached_response

    doc_id = "test-doc-id"
    query = "What is photosynthesis?"
    response = {"answer": "It is a process", "citations": []}

    cached = await get_cached_response(redis_client, doc_id, query)
    assert cached is None

    await set_cached_response(redis_client, doc_id, query, response)

    cached = await get_cached_response(redis_client, doc_id, query)
    assert cached is not None
    assert cached["answer"] == "It is a process"


@pytest.mark.asyncio
async def test_cache_normalized_query(redis_client):
    from src.tutor.cache import get_cached_response, set_cached_response

    doc_id = "test-doc-id"
    response = {"answer": "It works"}

    await set_cached_response(redis_client, doc_id, "  What Is THIS?  ", response)

    cached = await get_cached_response(redis_client, doc_id, "what is this?")
    assert cached is not None
    assert cached["answer"] == "It works"


@pytest.mark.asyncio
async def test_cache_different_docs(redis_client):
    from src.tutor.cache import get_cached_response, set_cached_response

    query = "Same question"
    await set_cached_response(redis_client, "doc1", query, {"answer": "Answer 1"})
    await set_cached_response(redis_client, "doc2", query, {"answer": "Answer 2"})

    c1 = await get_cached_response(redis_client, "doc1", query)
    c2 = await get_cached_response(redis_client, "doc2", query)
    assert c1["answer"] == "Answer 1"
    assert c2["answer"] == "Answer 2"
