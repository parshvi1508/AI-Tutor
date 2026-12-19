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
        # When set, embedding inference is delegated to the standalone
        # embedding_service/ (mirrors OCR_SERVICE_URL in src/api/deps.py), so
        # the ~438MB e5-base-v2 weights aren't loaded into this process.
        # Empty means load the model locally, as before the split.
        self._service_url = settings.EMBEDDING_SERVICE_URL
        self._service_api_key = settings.EMBEDDING_SERVICE_API_KEY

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

    def _embed_remote_batch(self, prefixed_texts: list[str]) -> list[list[float]]:
        import httpx

        headers = {}
        if self._service_api_key:
            headers["Authorization"] = f"Bearer {self._service_api_key}"

        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                f"{self._service_url.rstrip('/')}/v1/embed",
                json={"texts": prefixed_texts, "model": self._model_name},
                headers=headers,
            )
            response.raise_for_status()
            return response.json()["embeddings"]

    def _encode_batches(self, prefixed_texts: list[str]) -> list[list[float]]:
        all_embeddings: list[list[float]] = []
        for i in range(0, len(prefixed_texts), BATCH_SIZE):
            batch = prefixed_texts[i : i + BATCH_SIZE]
            if self._service_url:
                all_embeddings.extend(self._embed_remote_batch(batch))
                continue
            self._load_model()
            embeddings = self._model.encode(batch, normalize_embeddings=True, show_progress_bar=False)
            for emb in embeddings:
                vec = emb.tolist() if isinstance(emb, np.ndarray) else list(emb)
                all_embeddings.append(vec)
        return all_embeddings

    def embed_texts_sync(self, texts: list[str]) -> list[list[float]]:
        prefixed = self._prefix_passages(texts)
        return self._encode_batches(prefixed)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return self.embed_texts_sync(texts)

    def embed_query_sync(self, query: str) -> list[float]:
        prefixed = [self._prefix_query(query)]
        return self._encode_batches(prefixed)[0]

    async def embed_query(self, query: str) -> list[float]:
        return self.embed_query_sync(query)
