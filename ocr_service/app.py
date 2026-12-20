"""Standalone OCR service: runs the memory-heavy part of the pipeline
(Surya detection/recognition, camelot table extraction, pix2tex equation
extraction) in its own deployable process, so a big scanned textbook can't
push the main API's instance over its memory limit.

Deploy separately from the main app (see render.yaml's ocr-service entry,
ocr_service/Dockerfile). The main app calls POST /v1/extract instead of
running src.ocr.extractor/pipeline locally whenever OCR_SERVICE_URL is set
(src/api/deps.py: _run_ocr_remote); with it unset, the main app still runs
everything in-process exactly as before this split, so a small/dev
deployment needs nothing extra.
"""

import asyncio
import logging
import os
import tempfile
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, Form, Header, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from ocr_service.process_pool import TerminableProcessPool
from src.models.document import Page
from src.ocr.extractor import extract_pdf_sync
from src.ocr.pipeline import enrich_tables_and_equations
from src.ocr.structurer import structure_pages

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)

OCR_SERVICE_API_KEY = os.environ.get("OCR_SERVICE_API_KEY", "")
DOCUMENT_PROCESSING_TIMEOUT_SECONDS = int(os.environ.get("DOCUMENT_PROCESSING_TIMEOUT_SECONDS", "3600"))

app = FastAPI(title="ai-tutor-ocr-service")
process_pool = TerminableProcessPool()


def _check_auth(authorization: str | None) -> None:
    if not OCR_SERVICE_API_KEY:
        return
    expected = f"Bearer {OCR_SERVICE_API_KEY}"
    import secrets as _secrets
    if not _secrets.compare_digest((authorization or "").encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Valid authentication required")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/v1/extract")
async def extract(
    file: UploadFile,
    document_id: str = Form(...),
    authorization: str | None = Header(None),
) -> JSONResponse:
    _check_auth(authorization)
    try:
        doc_id = UUID(document_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="document_id must be a UUID") from exc

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir) / f"{doc_id}.pdf"
        content = await file.read()
        tmp_path.write_bytes(content)

        try:
            raw_pages = await process_pool.run(
                extract_pdf_sync,
                (tmp_path, doc_id),
                timeout=DOCUMENT_PROCESSING_TIMEOUT_SECONDS,
            )
            pages: list[Page] = structure_pages(raw_pages, doc_id)

            loop = asyncio.get_running_loop()
            pages = await loop.run_in_executor(None, enrich_tables_and_equations, pages, tmp_path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except TimeoutError as exc:
            raise HTTPException(status_code=504, detail=str(exc)) from exc

    return JSONResponse({"pages": [p.model_dump(mode="json") for p in pages]})
