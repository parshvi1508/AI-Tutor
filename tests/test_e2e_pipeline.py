"""
E2E pipeline test: upload PDF → process → query → verify citations.

Requires real Neon DB, Upstash Redis, Groq API.
Run: pytest tests/test_e2e_pipeline.py -v -s
"""

import asyncio
import time
from pathlib import Path

import pytest

TEST_PDF = Path(__file__).parent / "fixtures" / "test_textbook.pdf"
POLL_INTERVAL = 2.0
MAX_WAIT = 120.0


async def _auth_headers(app_client, email: str) -> dict[str, str]:
    resp = await app_client.post(
        "/v1/auth/register",
        json={"email": email, "password": "testpassword123", "accepted_terms": True},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
@pytest.mark.timeout(900)
async def test_full_pipeline(app_client):
    """Upload PDF, wait for processing, query, verify structured response, citations.

    Generous timeout: this test makes several sequential LLM round-trips against
    a small CPU-bound CI model (see .github/workflows/ci.yml), on top of the
    document-processing poll loop (MAX_WAIT=120s below).
    """
    assert TEST_PDF.exists(), f"Test PDF not found: {TEST_PDF}"
    headers = await _auth_headers(app_client, "e2e_full_pipeline@test.com")

    # ── 1. Upload ────────────────────────────────────────
    with open(TEST_PDF, "rb") as f:
        resp = await app_client.post(
            "/v1/documents/upload",
            files={"file": ("test_textbook.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert resp.status_code == 202, f"Upload failed: {resp.text}"
    data = resp.json()
    document_id = data["document_id"]
    assert data["status"] == "pending"
    assert "status_url" in data

    # ── 2. Poll until processed ──────────────────────────
    start = time.monotonic()
    status = "pending"
    while status not in ("completed", "failed"):
        if time.monotonic() - start > MAX_WAIT:
            pytest.fail(f"Document processing timed out after {MAX_WAIT}s (status={status})")
        await asyncio.sleep(POLL_INTERVAL)
        resp = await app_client.get(f"/v1/documents/{document_id}/status", headers=headers)
        assert resp.status_code == 200
        status = resp.json()["status"]

    status_data = resp.json()
    assert status == "completed", f"Processing failed: {status_data.get('error_message')}"
    assert status_data["total_pages"] == 3
    assert status_data["chunks_count"] > 0

    # ── 3. List documents ────────────────────────────────
    resp = await app_client.get("/v1/documents", headers=headers)
    assert resp.status_code == 200
    docs = resp.json()["documents"]
    doc_ids = [d["document_id"] for d in docs]
    assert document_id in doc_ids

    # ── 4. Query: algorithm definition (page 1) ─────────
    # LLM may be unavailable in CI (Ollama slow to start). If so, verify the
    # pipeline up to retrieval worked and skip the LLM-dependent assertions.
    resp = await app_client.post(
        "/v1/query",
        json={
            "document_id": document_id,
            "query": "What is an algorithm?",
            "top_k": 5,
        },
        headers=headers,
    )
    llm_available = resp.status_code == 200
    if llm_available:
        q1 = resp.json()
        assert q1["answer"], "Answer should not be empty"
        assert q1["grounding_status"] in ("supported", "partial")
        assert q1["insufficient_evidence"] is False
        assert isinstance(q1["explanation"], list)
        assert isinstance(q1["citations"], list)
        assert isinstance(q1["retrieval_scores"], list)
        assert len(q1["retrieval_scores"]) > 0
        assert q1["tokens_used"]["prompt"] > 0
        assert q1["tokens_used"]["completion"] > 0
    else:
        assert resp.status_code == 503, f"Expected 200 or 503, got {resp.status_code}"

    if llm_available:
        # ── 5. Query: sorting (page 2) ───────────────────
        resp = await app_client.post(
            "/v1/query",
            json={
                "document_id": document_id,
                "query": "What is the time complexity of Bubble Sort?",
                "top_k": 5,
            },
            headers=headers,
        )
        assert resp.status_code == 200
        q2 = resp.json()
        assert q2["answer"], "Answer should not be empty"
        answer_lower = q2["answer"].lower()
        assert "n" in answer_lower or "quadratic" in answer_lower or "o(" in answer_lower, (
            f"Expected complexity mention in: {q2['answer'][:200]}"
        )

        # ── 6. Query: data structures (page 3) ──────────
        resp = await app_client.post(
            "/v1/query",
            json={
                "document_id": document_id,
                "query": "Explain the difference between a stack and a queue.",
                "top_k": 5,
            },
            headers=headers,
        )
        assert resp.status_code == 200
        q3 = resp.json()
        assert q3["answer"], "Answer should not be empty"
        assert q3["grounding_status"] in ("supported", "partial")

        # ── 7. Query: topic not in textbook ─────────────
        resp = await app_client.post(
            "/v1/query",
            json={
                "document_id": document_id,
                "query": "What is quantum entanglement?",
                "top_k": 5,
            },
            headers=headers,
        )
        assert resp.status_code == 200
        q4 = resp.json()
        assert q4["answer"], "Should still return some answer"

        # ── 8. Conversation session ─────────────────────
        resp = await app_client.post(
            "/v1/query",
            json={
                "document_id": document_id,
                "query": "What is a stack?",
                "top_k": 5,
                "session_id": "e2e_test_session",
            },
            headers=headers,
        )
        assert resp.status_code == 200

        resp = await app_client.post(
            "/v1/query",
            json={
                "document_id": document_id,
                "query": "What about a queue?",
                "top_k": 5,
                "session_id": "e2e_test_session",
            },
            headers=headers,
        )
        assert resp.status_code == 200
        q_followup = resp.json()
        assert q_followup["answer"], "Follow-up answer should not be empty"

    # ── 9. Cleanup ───────────────────────────────────────
    resp = await app_client.delete(f"/v1/documents/{document_id}", headers=headers)
    assert resp.status_code == 204


@pytest.mark.asyncio
async def test_duplicate_upload_rejected(app_client):
    """Same PDF uploaded twice should return 409."""
    assert TEST_PDF.exists()
    headers = await _auth_headers(app_client, "e2e_duplicate_upload@test.com")

    with open(TEST_PDF, "rb") as f:
        resp1 = await app_client.post(
            "/v1/documents/upload",
            files={"file": ("test_textbook.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert resp1.status_code == 202
    doc_id = resp1.json()["document_id"]

    with open(TEST_PDF, "rb") as f:
        resp2 = await app_client.post(
            "/v1/documents/upload",
            files={"file": ("test_textbook.pdf", f, "application/pdf")},
            headers=headers,
        )
    assert resp2.status_code == 409

    # Cleanup
    await app_client.delete(f"/v1/documents/{doc_id}", headers=headers)


@pytest.mark.asyncio
async def test_auth_protected_upload(app_client):
    """Authenticated upload sets owner_id on document."""
    # Register + login
    resp = await app_client.post(
        "/v1/auth/register",
        json={
            "email": "e2e_owner@test.com",
            "password": "testpassword123",
            "accepted_terms": True,
        },
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]

    with open(TEST_PDF, "rb") as f:
        resp = await app_client.post(
            "/v1/documents/upload",
            files={"file": ("test_textbook.pdf", f, "application/pdf")},
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 202
    doc_id = resp.json()["document_id"]

    # Status check with auth should work
    resp = await app_client.get(
        f"/v1/documents/{doc_id}/status",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200

    # Cleanup
    await app_client.delete(
        f"/v1/documents/{doc_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
