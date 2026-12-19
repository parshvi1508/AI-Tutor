import pytest
from embedding_service import app as app_module
from fastapi.testclient import TestClient


class _FakeEmbedder:
    def encode(self, texts):
        return [[float(len(t)), 0.0, 0.0, 1.0] for t in texts]


class _FakeCrossEncoder:
    def predict(self, pairs):
        return [float(len(passage)) for _, passage in pairs]


@pytest.fixture(autouse=True)
def fake_models(monkeypatch):
    """Covers the HTTP contract only; tests/test_embedding.py and
    tests/test_reranker.py exercise the real models."""
    monkeypatch.setattr(app_module, "embedding_model", _FakeEmbedder())
    monkeypatch.setattr(app_module, "cross_encoder", _FakeCrossEncoder())


@pytest.fixture
def client():
    return TestClient(app_module.app)


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_embed_returns_vectors(client):
    response = client.post("/v1/embed", json={"texts": ["hello", "worlds"]})
    assert response.status_code == 200
    assert [v[0] for v in response.json()["embeddings"]] == [5.0, 6.0]


def test_embed_empty_texts(client):
    response = client.post("/v1/embed", json={"texts": []})
    assert response.status_code == 200
    assert response.json() == {"embeddings": []}


def test_rerank_returns_one_score_per_passage(client):
    response = client.post("/v1/rerank", json={"query": "q", "passages": ["a", "bbb"]})
    assert response.status_code == 200
    assert response.json() == {"scores": [1.0, 3.0]}


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/v1/embed", {"texts": ["x"] * 257}),
        ("/v1/embed", {"texts": ["hi"], "model": "some-other-model"}),
        ("/v1/rerank", {"query": "q", "passages": ["x"] * 257}),
        ("/v1/rerank", {"query": "q", "passages": ["x"], "model": "some-other-model"}),
    ],
)
def test_rejects_oversized_or_mismatched_requests(client, path, body):
    assert client.post(path, json=body).status_code == 400


def test_rejects_overlong_text(client):
    body = {"texts": ["x" * (app_module.MAX_TEXT_CHARS + 1)]}
    assert client.post("/v1/embed", json=body).status_code == 422


@pytest.mark.parametrize(
    ("path", "body"), [("/v1/embed", {"texts": ["hi"]}), ("/v1/rerank", {"query": "q", "passages": ["x"]})]
)
def test_requires_auth_when_configured(client, monkeypatch, path, body):
    monkeypatch.setattr(app_module, "EMBEDDING_SERVICE_API_KEY", "secret")
    assert client.post(path, json=body).status_code == 401
    assert client.post(path, json=body, headers={"Authorization": "Bearer secret"}).status_code == 200
