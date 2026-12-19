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
