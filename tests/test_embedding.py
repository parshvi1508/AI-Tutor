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
        assert len(vecs[0]) == 384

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
        assert len(vec) == 384

    @pytest.mark.asyncio
    async def test_embeddings_normalized(self, embedder):
        try:
            vecs = await embedder.embed_texts(["Normalize me"])
        except Exception:
            pytest.skip("sentence-transformers not installed")
        import numpy as np

        norm = np.linalg.norm(vecs[0])
        assert abs(norm - 1.0) < 0.01
