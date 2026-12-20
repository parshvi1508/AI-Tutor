"""Standalone inference service: text embeddings and passage reranking, kept
out of the main API process so neither model counts against its memory limit.

Both models run on ONNX Runtime (src/indexing/onnx_backend.py), without torch.
The main app calls this service whenever EMBEDDING_SERVICE_URL is set and runs
the same models in-process when it is not, so a dev setup needs nothing extra.
"""

import logging
import os
import secrets
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from src.indexing.onnx_backend import OnnxCrossEncoder, OnnxEmbeddingModel

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))

EMBEDDING_SERVICE_API_KEY = os.environ.get("EMBEDDING_SERVICE_API_KEY", "")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "intfloat/e5-base-v2")
CROSS_ENCODER_MODEL = os.environ.get("CROSS_ENCODER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
MAX_TEXTS_PER_REQUEST = 256
MAX_TEXT_CHARS = 20_000

embedding_model = OnnxEmbeddingModel(EMBEDDING_MODEL)
cross_encoder = OnnxCrossEncoder(CROSS_ENCODER_MODEL)


def _preload() -> None:
    embedding_model.load()
    cross_encoder.load()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # In the background, so health checks pass while the models load. A request
    # that arrives first waits on the same load; a failed load is retried then.
    threading.Thread(target=_preload, daemon=True).start()
    yield


app = FastAPI(title="ai-tutor-embedding-service", lifespan=lifespan)

# One inference at a time: concurrent batches would each add their own peak
# allocation, which is what a small instance cannot absorb.
_inference_lock = threading.Lock()

Text = Annotated[str, Field(max_length=MAX_TEXT_CHARS)]


def _authorize(authorization: str | None) -> None:
    if not EMBEDDING_SERVICE_API_KEY:
        return
    expected = f"Bearer {EMBEDDING_SERVICE_API_KEY}"
    if not secrets.compare_digest((authorization or "").encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Valid authentication required")


def _validate(count: int, requested_model: str | None, served_model: str) -> None:
    if count > MAX_TEXTS_PER_REQUEST:
        raise HTTPException(status_code=400, detail=f"At most {MAX_TEXTS_PER_REQUEST} texts per request")
    if requested_model and requested_model != served_model:
        raise HTTPException(status_code=400, detail=f"This service serves {served_model}, not {requested_model}")


class EmbedRequest(BaseModel):
    texts: list[Text]
    model: str | None = None


class EmbedResponse(BaseModel):
    embeddings: list[list[float]]


class RerankRequest(BaseModel):
    query: Text
    passages: list[Text]
    model: str | None = None


class RerankResponse(BaseModel):
    scores: list[float]


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


# Plain `def`, so FastAPI runs inference in its thread pool and /health keeps
# answering during a long batch.
@app.post("/v1/embed")
def embed(request: EmbedRequest, authorization: str | None = Header(None)) -> EmbedResponse:
    _authorize(authorization)
    _validate(len(request.texts), request.model, EMBEDDING_MODEL)
    with _inference_lock:
        return EmbedResponse(embeddings=embedding_model.encode(request.texts))


@app.post("/v1/rerank")
def rerank(request: RerankRequest, authorization: str | None = Header(None)) -> RerankResponse:
    _authorize(authorization)
    _validate(len(request.passages), request.model, CROSS_ENCODER_MODEL)
    pairs = [(request.query, passage) for passage in request.passages]
    with _inference_lock:
        return RerankResponse(scores=cross_encoder.predict(pairs))
