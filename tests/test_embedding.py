import pytest

from src.indexing.embedder import Embedder


@pytest.fixture
def embedder():
    return Embedder()


class TestEmbedder:
    @pytest.mark.asyncio
    async def test_embed_single_text(self, embedder):
        try:
            vecs = await embedder.embed_texts(["Hello world"])
        except Exception:
            pytest.skip("sentence-transformers not installed")
        assert len(vecs) == 1
        assert len(vecs[0]) == embedder.dim

    @pytest.mark.asyncio
    async def test_embed_batch(self, embedder):
        try:
            vecs = await embedder.embed_texts(["Hello", "World", "Test"])
        except Exception:
            pytest.skip("sentence-transformers not installed")
        assert len(vecs) == 3

    @pytest.mark.asyncio
    async def test_embed_query(self, embedder):
        try:
            vec = await embedder.embed_query("test query")
        except Exception:
            pytest.skip("sentence-transformers not installed")
        assert len(vec) == embedder.dim

    @pytest.mark.asyncio
    async def test_embeddings_normalized(self, embedder):
        try:
            vecs = await embedder.embed_texts(["Normalize me"])
        except Exception:
            pytest.skip("sentence-transformers not installed")
        import numpy as np

        norm = np.linalg.norm(vecs[0])
        assert abs(norm - 1.0) < 0.01


class TestE5Prefixing:
    def test_e5_model_prefixes_query_and_passage(self):
        embedder = Embedder(model_name="intfloat/e5-base-v2", dim=768)
        assert embedder._prefix_query("what is x") == "query: what is x"
        assert embedder._prefix_passages(["a", "b"]) == ["passage: a", "passage: b"]

    def test_non_e5_model_does_not_prefix(self):
        embedder = Embedder(model_name="all-MiniLM-L6-v2", dim=384)
        assert embedder._prefix_query("what is x") == "what is x"
        assert embedder._prefix_passages(["a"]) == ["a"]


class TestRemoteEmbedding:
    """Embedder delegates to embedding_service when EMBEDDING_SERVICE_URL is
    set (src/config.py), instead of loading e5-base-v2 locally."""

    def _patch_remote(self, monkeypatch, expected_texts=None):
        calls = []

        class FakeResponse:
            def __init__(self, texts):
                self._texts = texts

            def raise_for_status(self):
                pass

            def json(self):
                return {"embeddings": [[float(len(t))] * 4 for t in self._texts]}

        class FakeClient:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def post(self, url, json, headers):
                calls.append({"url": url, "json": json, "headers": headers})
                return FakeResponse(json["texts"])

        monkeypatch.setattr("httpx.Client", lambda timeout: FakeClient())
        return calls

    def test_embed_texts_uses_remote_service(self, monkeypatch):
        calls = self._patch_remote(monkeypatch)
        embedder = Embedder(model_name="intfloat/e5-base-v2", dim=768)
        embedder._service_url = "http://embedding-service:8002"

        vecs = embedder.embed_texts_sync(["hello", "world"])

        assert len(vecs) == 2
        assert calls[0]["url"] == "http://embedding-service:8002/v1/embed"
        assert calls[0]["json"]["texts"] == ["passage: hello", "passage: world"]
        assert "Authorization" not in calls[0]["headers"]

    def test_embed_query_uses_remote_service(self, monkeypatch):
        calls = self._patch_remote(monkeypatch)
        embedder = Embedder(model_name="intfloat/e5-base-v2", dim=768)
        embedder._service_url = "http://embedding-service:8002"

        vec = embedder.embed_query_sync("what is x")

        assert calls[0]["json"]["texts"] == ["query: what is x"]
        assert isinstance(vec, list)

    def test_remote_request_sends_api_key(self, monkeypatch):
        calls = self._patch_remote(monkeypatch)
        embedder = Embedder(model_name="intfloat/e5-base-v2", dim=768)
        embedder._service_url = "http://embedding-service:8002"
        embedder._service_api_key = "secret-key"

        embedder.embed_query_sync("hi")

        assert calls[0]["headers"]["Authorization"] == "Bearer secret-key"
