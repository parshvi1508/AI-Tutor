import pytest


async def _auth_headers(app_client, email: str) -> dict[str, str]:
    resp = await app_client.post(
        "/v1/auth/register",
        json={"email": email, "password": "testpassword123"},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_health_returns_200(app_client):
    resp = await app_client.get("/v1/health")
    assert resp.status_code in (200, 503)
    data = resp.json()
    assert "status" in data
    assert "components" in data
    assert "database" in data["components"]
    assert "redis" in data["components"]


@pytest.mark.asyncio
async def test_list_documents_empty(app_client):
    headers = await _auth_headers(app_client, "list_empty@example.com")
    resp = await app_client.get("/v1/documents", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["documents"] == []


@pytest.mark.asyncio
async def test_list_documents_requires_auth(app_client):
    resp = await app_client.get("/v1/documents")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_upload_requires_auth(app_client):
    resp = await app_client.post(
        "/v1/documents/upload",
        files={"file": ("test.txt", b"not a pdf", "text/plain")},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_upload_non_pdf(app_client):
    headers = await _auth_headers(app_client, "upload_non_pdf@example.com")
    resp = await app_client.post(
        "/v1/documents/upload",
        files={"file": ("test.txt", b"not a pdf", "text/plain")},
        headers=headers,
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_file"


@pytest.mark.asyncio
async def test_document_status_not_found(app_client):
    headers = await _auth_headers(app_client, "status_not_found@example.com")
    resp = await app_client.get("/v1/documents/00000000-0000-0000-0000-000000000000/status", headers=headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_not_found(app_client):
    headers = await _auth_headers(app_client, "delete_not_found@example.com")
    resp = await app_client.delete("/v1/documents/00000000-0000-0000-0000-000000000000", headers=headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_query_requires_auth(app_client):
    resp = await app_client.post(
        "/v1/query",
        json={
            "document_id": "00000000-0000-0000-0000-000000000000",
            "query": "What is photosynthesis?",
        },
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_query_empty_string(app_client):
    headers = await _auth_headers(app_client, "query_empty@example.com")
    resp = await app_client.post(
        "/v1/query",
        json={
            "document_id": "00000000-0000-0000-0000-000000000000",
            "query": "",
        },
        headers=headers,
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_query_document_not_found(app_client):
    headers = await _auth_headers(app_client, "query_not_found@example.com")
    resp = await app_client.post(
        "/v1/query",
        json={
            "document_id": "00000000-0000-0000-0000-000000000000",
            "query": "What is photosynthesis?",
        },
        headers=headers,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_synthesize_empty_text(app_client):
    resp = await app_client.post("/v1/voice/synthesize", json={"text": ""})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_synthesize_requires_auth(app_client):
    resp = await app_client.post("/v1/voice/synthesize", json={"text": "Hello world"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_synthesize_tts_unavailable(app_client):
    headers = await _auth_headers(app_client, "synthesize_unavailable@example.com")
    resp = await app_client.post(
        "/v1/voice/synthesize",
        json={"text": "Hello world"},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["text"] == "Hello world"
    assert data["audio"] is None


# ── Auth tests ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_register_and_login(app_client):
    resp = await app_client.post(
        "/v1/auth/register",
        json={
            "email": "test@example.com",
            "password": "testpassword123",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"

    resp = await app_client.post(
        "/v1/auth/login",
        json={
            "email": "test@example.com",
            "password": "testpassword123",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data

    resp = await app_client.get(
        "/v1/auth/me",
        headers={
            "Authorization": f"Bearer {data['access_token']}",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["email"] == "test@example.com"


@pytest.mark.asyncio
async def test_login_wrong_password(app_client):
    await app_client.post(
        "/v1/auth/register",
        json={
            "email": "wrong@example.com",
            "password": "testpassword123",
        },
    )
    resp = await app_client.post(
        "/v1/auth/login",
        json={
            "email": "wrong@example.com",
            "password": "wrongpassword",
        },
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_me_without_token(app_client):
    resp = await app_client.get("/v1/auth/me")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_duplicate_register(app_client):
    await app_client.post(
        "/v1/auth/register",
        json={
            "email": "dup@example.com",
            "password": "testpassword123",
        },
    )
    resp = await app_client.post(
        "/v1/auth/register",
        json={
            "email": "dup@example.com",
            "password": "testpassword123",
        },
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_refresh_token(app_client):
    resp = await app_client.post(
        "/v1/auth/register",
        json={
            "email": "refresh@example.com",
            "password": "testpassword123",
        },
    )
    refresh = resp.json()["refresh_token"]

    resp = await app_client.post(
        "/v1/auth/refresh",
        json={
            "refresh_token": refresh,
        },
    )
    assert resp.status_code == 200
    assert "access_token" in resp.json()
