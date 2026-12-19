"""Standalone embedding service: runs the memory-heavy sentence-transformers
model (e5-base-v2, ~438MB of weights) in its own deployable process, so a
busy retrieval/indexing workload can't push the main API's instance over its
memory limit.

Deploy separately from the main app (see render.yaml's embedding-service
entry, embedding_service/Dockerfile). The main app calls POST /v1/embed
instead of loading the model locally whenever EMBEDDING_SERVICE_URL is set
(src/indexing/embedder.py: Embedder._embed_remote_batch); with it unset, the
main app still embeds in-process exactly as before this split, so a
small/dev deployment needs nothing extra.
"""

import logging
import os
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)

EMBEDDING_SERVICE_API_KEY = os.environ.get("EMBEDDING_SERVICE_API_KEY", "")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "intfloat/e5-base-v2")
MAX_TEXTS_PER_REQUEST = 256

app = FastAPI(title="ai-tutor-embedding-service")

_model: Any = None


def _check_auth(authorization: str | None) -> None:
    if not EMBEDDING_SERVICE_API_KEY:
        return
    expected = f"Bearer {EMBEDDING_SERVICE_API_KEY}"
    if authorization != expected:
        raise HTTPException(status_code=401, detail="Valid authentication required")


def _get_model():
    global _model
    if _model is not None:
        return _model
    from sentence_transformers import SentenceTransformer

    logger.info("Loading embedding model: %s", EMBEDDING_MODEL)
    _model = SentenceTransformer(EMBEDDING_MODEL)
    return _model


class EmbedRequest(BaseModel):
    texts: list[str]
    model: str | None = None


class EmbedResponse(BaseModel):
    embeddings: list[list[float]]


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/v1/embed", response_model=EmbedResponse)
async def embed(
    request: EmbedRequest,
    authorization: str | None = Header(None),
) -> EmbedResponse:
    _check_auth(authorization)

    if not request.texts:
        return EmbedResponse(embeddings=[])
    if len(request.texts) > MAX_TEXTS_PER_REQUEST:
        raise HTTPException(
            status_code=400,
            detail=f"At most {MAX_TEXTS_PER_REQUEST} texts per request",
        )
    if request.model and request.model != EMBEDDING_MODEL:
        raise HTTPException(
            status_code=400,
            detail=f"This service serves {EMBEDDING_MODEL}, not {request.model}",
        )

    model = _get_model()
    embeddings = model.encode(request.texts, normalize_embeddings=True, show_progress_bar=False)
    return EmbedResponse(embeddings=[e.tolist() for e in embeddings])
