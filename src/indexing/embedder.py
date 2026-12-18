import logging

import numpy as np

logger = logging.getLogger(__name__)

BATCH_SIZE = 64


class Embedder:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self._model_name = model_name
        self._model = None

    def _load_model(self):
        if self._model is not None:
            return
        from sentence_transformers import SentenceTransformer
        logger.info("Loading embedding model: %s", self._model_name)
        self._model = SentenceTransformer(self._model_name)

    def embed_texts_sync(self, texts: list[str]) -> list[list[float]]:
        self._load_model()
        all_embeddings: list[list[float]] = []
        for i in range(0, len(texts), BATCH_SIZE):
            batch = texts[i : i + BATCH_SIZE]
            embeddings = self._model.encode(
                batch, normalize_embeddings=True, show_progress_bar=False
            )
            for emb in embeddings:
                vec = emb.tolist() if isinstance(emb, np.ndarray) else list(emb)
                all_embeddings.append(vec)
        return all_embeddings

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return self.embed_texts_sync(texts)

    def embed_query_sync(self, query: str) -> list[float]:
        self._load_model()
        embedding = self._model.encode(
            [query], normalize_embeddings=True, show_progress_bar=False
        )
        vec = embedding[0]
        return vec.tolist() if isinstance(vec, np.ndarray) else list(vec)

    async def embed_query(self, query: str) -> list[float]:
        return self.embed_query_sync(query)
