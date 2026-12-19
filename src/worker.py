"""Celery worker for durable OCR/document processing (spec 7.2).

Run with: celery -A src.worker worker --loglevel=info
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from uuid import UUID

from celery import Celery
from celery.utils.log import get_task_logger

from src.config import settings

logger = get_task_logger(__name__)
logging.getLogger("celery").setLevel(getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO))

celery_app = Celery("ai_tutor", broker=settings.REDIS_URL, backend=settings.REDIS_URL)
celery_app.conf.update(
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    task_track_started=True,
)


def _resolve_pdf_path(document_id: UUID, original_path: Path) -> Path:
    """On a retry, the original temp file was already moved into permanent
    storage by the first attempt's cleanup step; fall back to that location."""
    if original_path.exists():
        return original_path
    preserved = Path(settings.PDF_STORAGE_DIR) / f"{document_id}.pdf"
    if preserved.exists():
        return preserved
    raise FileNotFoundError(f"PDF for document {document_id} not found at {original_path} or {preserved}")


async def _run_processing(document_id: UUID, file_path: Path) -> None:
    from src.api.deps import process_document
    from src.db import create_pool

    pool = await create_pool()
    try:
        await process_document(document_id, file_path, pool)
        row = await pool.fetchrow(
            "SELECT processing_status, error_message FROM documents WHERE document_id = $1",
            document_id,
        )
        if row and row["processing_status"] == "failed":
            raise RuntimeError(row["error_message"] or "Document processing failed")
    finally:
        await pool.close()


@celery_app.task(
    bind=True,
    max_retries=settings.CELERY_TASK_MAX_RETRIES,
    acks_late=True,
    soft_time_limit=settings.DOCUMENT_PROCESSING_TIMEOUT_SECONDS,
    time_limit=settings.DOCUMENT_PROCESSING_TIMEOUT_SECONDS + 60,
)
def process_document_task(self, document_id: str, file_path: str) -> None:
    doc_id = UUID(document_id)
    pdf_path = _resolve_pdf_path(doc_id, Path(file_path))

    try:
        asyncio.run(_run_processing(doc_id, pdf_path))
    except Exception as exc:
        logger.exception("process_document_task failed for %s (attempt %d)", document_id, self.request.retries + 1)
        try:
            raise self.retry(exc=exc, countdown=10 * (2**self.request.retries))
        except self.MaxRetriesExceededError:
            logger.error("process_document_task exhausted retries for %s; left in failed state", document_id)
