import logging
from typing import Any

import numpy as np

from src.config import settings

logger = logging.getLogger(__name__)

BATCH_SIZE = 64


def _is_e5_model(model_name: str) -> bool:
    return "e5-" in model_name.lower()


class Embedder:
    def __init__(self, model_name: str | None = None, dim: int | None = None):
        self._model_name = model_name or settings.EMBEDDING_MODEL
        self._dim = dim or settings.EMBEDDING_DIM
        self._model: Any = None
        self._is_e5 = _is_e5_model(self._model_name)

    @property
    def dim(self) -> int:
        return self._dim

    def _load_model(self):
        if self._model is not None:
            return
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model: %s", self._model_name)
        self._model = SentenceTransformer(self._model_name)

    def _prefix_passages(self, texts: list[str]) -> list[str]:
        if not self._is_e5:
            return texts
        return [f"passage: {t}" for t in texts]

    def _prefix_query(self, text: str) -> str:
        if not self._is_e5:
            return text
        return f"query: {text}"

    def embed_texts_sync(self, texts: list[str]) -> list[list[float]]:
        self._load_model()
        prefixed = self._prefix_passages(texts)
        all_embeddings: list[list[float]] = []
        for i in range(0, len(prefixed), BATCH_SIZE):
            batch = prefixed[i : i + BATCH_SIZE]
            embeddings = self._model.encode(batch, normalize_embeddings=True, show_progress_bar=False)
            for emb in embeddings:
                vec = emb.tolist() if isinstance(emb, np.ndarray) else list(emb)
                all_embeddings.append(vec)
        return all_embeddings

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return self.embed_texts_sync(texts)

    def embed_query_sync(self, query: str) -> list[float]:
        self._load_model()
        embedding = self._model.encode([self._prefix_query(query)], normalize_embeddings=True, show_progress_bar=False)
        vec = embedding[0]
        return vec.tolist() if isinstance(vec, np.ndarray) else list(vec)

    async def embed_query(self, query: str) -> list[float]:
        return self.embed_query_sync(query)
