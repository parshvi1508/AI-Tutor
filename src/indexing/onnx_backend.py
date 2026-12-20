"""Torch-free text models (bi-encoder and cross-encoder) on ONNX Runtime.

Importing torch through sentence-transformers costs more resident memory than
the models themselves, which is what pushed a 512MB instance into OOM. This
module is shared by the main API and embedding_service/, so it must not import
src.config (the service has none of the API's required env vars).
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:
    from collections.abc import Sequence

MAX_TOKENS = 512
# Attention memory grows with batch * length^2, and textbook chunks usually fill
# MAX_TOKENS: four at once exceeded a 512MB instance. On the single thread used
# here a larger batch is not faster either. It also keeps ONNX Runtime's memory
# arena (on by default) small; without the arena, peaks were higher and erratic.
BATCH_SIZE = 1

# model name -> (repo, int8 file). Both are int8 exports of the same weights.
ONNX_FILES = {
    "intfloat/e5-base-v2": ("Xenova/e5-base-v2", "onnx/model_quantized.onnx"),
    "cross-encoder/ms-marco-MiniLM-L-6-v2": (
        "cross-encoder/ms-marco-MiniLM-L6-v2",
        "onnx/model_qint8_avx512_vnni.onnx",
    ),
}


class _OnnxModel:
    def __init__(self, model_name: str) -> None:
        if model_name not in ONNX_FILES:
            raise ValueError(f"No ONNX export configured for {model_name}")
        self._model_name = model_name
        self._session: Any = None
        self._tokenizer: Any = None
        self._lock = threading.Lock()

    def load(self) -> None:
        with self._lock:
            if self._session is not None:
                return
            import onnxruntime as ort
            from huggingface_hub import hf_hub_download
            from tokenizers import Tokenizer

            repo, onnx_file = ONNX_FILES[self._model_name]
            tokenizer = Tokenizer.from_file(hf_hub_download(repo, "tokenizer.json"))
            tokenizer.enable_truncation(MAX_TOKENS)
            tokenizer.enable_padding()
            options = ort.SessionOptions()
            options.intra_op_num_threads = 1
            self._tokenizer = tokenizer
            self._session = ort.InferenceSession(
                hf_hub_download(repo, onnx_file), options, providers=["CPUExecutionProvider"]
            )

    def _run(self, batch: Sequence[Any]) -> tuple[np.ndarray, np.ndarray]:
        self.load()
        encodings = self._tokenizer.encode_batch(list(batch))
        mask = np.array([e.attention_mask for e in encodings], dtype=np.int64)
        available = {
            "input_ids": np.array([e.ids for e in encodings], dtype=np.int64),
            "attention_mask": mask,
            "token_type_ids": np.array([e.type_ids for e in encodings], dtype=np.int64),
        }
        inputs = {i.name: available[i.name] for i in self._session.get_inputs()}
        return self._session.run(None, inputs)[0], mask


class OnnxEmbeddingModel(_OnnxModel):
    """Mean-pooled, L2-normalised sentence embeddings."""

    def encode(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH_SIZE):
            hidden, mask = self._run(texts[start : start + BATCH_SIZE])
            weights = mask[..., None].astype(np.float32)
            pooled = (hidden * weights).sum(axis=1) / weights.sum(axis=1)
            pooled /= np.linalg.norm(pooled, axis=1, keepdims=True)
            vectors.extend(pooled.tolist())
        return vectors


class OnnxCrossEncoder(_OnnxModel):
    """Relevance logits for (query, passage) pairs; higher is better."""

    def predict(self, pairs: Sequence[tuple[str, str]]) -> list[float]:
        scores: list[float] = []
        for start in range(0, len(pairs), BATCH_SIZE):
            logits, _ = self._run(pairs[start : start + BATCH_SIZE])
            scores.extend(logits.reshape(-1).tolist())
        return scores
