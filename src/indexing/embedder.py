import asyncio
import logging
from typing import Any

from src.config import settings
from src.indexing.inference_client import post_json

logger = logging.getLogger(__name__)

# Sized so one remote request finishes well inside inference_client's timeout
# on a fractional-CPU instance.
# Inference is serialised, so a question asked during an upload waits for at
# most one of these requests (about 2s per full-length chunk on a slow CPU).
BATCH_SIZE = 2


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
        # the e5-base-v2 weights aren't loaded into this process.
        # Empty means load the model locally, as before the split.
        self._service_url = settings.EMBEDDING_SERVICE_URL
        self._service_api_key = settings.EMBEDDING_SERVICE_API_KEY

    @property
    def dim(self) -> int:
        return self._dim

    def _load_model(self):
        if self._model is not None:
            return
        from src.indexing.onnx_backend import OnnxEmbeddingModel

        logger.info("Loading embedding model: %s", self._model_name)
        self._model = OnnxEmbeddingModel(self._model_name)

    def _prefix_passages(self, texts: list[str]) -> list[str]:
        if not self._is_e5:
            return texts
        return [f"passage: {t}" for t in texts]

    def _prefix_query(self, text: str) -> str:
        if not self._is_e5:
            return text
        return f"query: {text}"

    def _embed_remote_batch(self, prefixed_texts: list[str]) -> list[list[float]]:
        payload = {"texts": prefixed_texts, "model": self._model_name}
        body = post_json(self._service_url, "/v1/embed", payload, self._service_api_key)
        embeddings: list[list[float]] = body["embeddings"]
        if len(embeddings) != len(prefixed_texts):
            raise ValueError("Embedding service returned the wrong number of vectors")
        return embeddings

    def _encode_batches(self, prefixed_texts: list[str]) -> list[list[float]]:
        all_embeddings: list[list[float]] = []
        for i in range(0, len(prefixed_texts), BATCH_SIZE):
            batch = prefixed_texts[i : i + BATCH_SIZE]
            if self._service_url:
                all_embeddings.extend(self._embed_remote_batch(batch))
                continue
            self._load_model()
            all_embeddings.extend(self._model.encode(batch))
        return all_embeddings

    def embed_texts_sync(self, texts: list[str]) -> list[list[float]]:
        prefixed = self._prefix_passages(texts)
        return self._encode_batches(prefixed)

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self.embed_texts_sync, texts)

    def embed_query_sync(self, query: str) -> list[float]:
        prefixed = [self._prefix_query(query)]
        return self._encode_batches(prefixed)[0]

    async def embed_query(self, query: str) -> list[float]:
        return await asyncio.to_thread(self.embed_query_sync, query)
