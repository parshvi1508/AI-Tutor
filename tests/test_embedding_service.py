import pytest
from embedding_service import app as app_module
from fastapi.testclient import TestClient


class _FakeModel:
    def encode(self, texts, normalize_embeddings, show_progress_bar):
        import numpy as np

        return [np.array([float(len(t)), 0.0, 0.0, 1.0]) for t in texts]


@pytest.fixture(autouse=True)
def fake_model(monkeypatch):
    monkeypatch.setattr(app_module, "_model", _FakeModel())
    yield
    monkeypatch.setattr(app_module, "_model", None)


@pytest.fixture
def client():
    return TestClient(app_module.app)


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_embed_returns_vectors(client):
    response = client.post("/v1/embed", json={"texts": ["hello", "world"]})
    assert response.status_code == 200
    body = response.json()
    assert len(body["embeddings"]) == 2
    assert len(body["embeddings"][0]) == 4


def test_embed_empty_texts(client):
    response = client.post("/v1/embed", json={"texts": []})
    assert response.status_code == 200
    assert response.json() == {"embeddings": []}


def test_embed_rejects_too_many_texts(client):
    response = client.post("/v1/embed", json={"texts": ["x"] * 257})
    assert response.status_code == 400


def test_embed_rejects_mismatched_model(client):
    response = client.post("/v1/embed", json={"texts": ["hi"], "model": "some-other-model"})
    assert response.status_code == 400


def test_embed_requires_auth_when_configured(client, monkeypatch):
    monkeypatch.setattr(app_module, "EMBEDDING_SERVICE_API_KEY", "secret")
    response = client.post("/v1/embed", json={"texts": ["hi"]})
    assert response.status_code == 401

    response = client.post(
        "/v1/embed",
        json={"texts": ["hi"]},
        headers={"Authorization": "Bearer secret"},
    )
    assert response.status_code == 200
