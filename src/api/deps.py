import asyncio
import hashlib
import logging
import multiprocessing
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TypeVar
from uuid import UUID

import asyncpg
import redis.asyncio as aioredis
from openai import AsyncOpenAI

from src.config import settings
from src.indexing.embedder import Embedder
from src.voice.stt import SpeechToText
from src.voice.tts import TextToSpeech

thread_pool = ThreadPoolExecutor(max_workers=2)

logger = logging.getLogger(__name__)

_T = TypeVar("_T")


class _TerminableProcessPool:
    """A single-worker OCR subprocess pool that a hung call can actually be
    killed from, unlike concurrent.futures.ProcessPoolExecutor.

    ProcessPoolExecutor has no public way to stop a work item once its
    worker process has started it — cancelling the asyncio-side future (or
    even calling executor.shutdown()) just abandons waiting for it while the
    worker keeps running the stuck call in the background, leaking a process
    (and, for Surya, its loaded model) every time OCR wedges. This wraps
    multiprocessing.pool.Pool instead: Pool.terminate() sends SIGTERM to its
    worker immediately, so a timeout can genuinely reclaim the process.

    Sized for a single-gunicorn-worker, small-instance deployment: one OCR
    subprocess at a time, since each Surya load is several hundred MB and a
    second concurrent one is what pushes a 512MB-class instance into OOM.
    """

    def __init__(self) -> None:
        # Held for a whole run, so a second upload waits for the first one's
        # subprocess to exit instead of doubling peak memory.
        self._lock = asyncio.Lock()
        # Dedicated, not the shared thread_pool: this thread just blocks on
        # async_result.get(timeout) for however long OCR takes (up to
        # DOCUMENT_PROCESSING_TIMEOUT_SECONDS), and must not starve
        # thread_pool's other, normally-brief, work.
        self._wait_executor = ThreadPoolExecutor(max_workers=1)

    @staticmethod
    def _run_once(fn: Callable[..., _T], args: tuple, timeout: float) -> _T:
        # One subprocess per document: its memory goes back to the OS before
        # embedding and answering need it. Leaving the block terminates it.
        with multiprocessing.get_context("spawn").Pool(processes=1) as pool:
            result: _T = pool.apply_async(fn, args).get(timeout)
            return result

    async def run(self, fn: Callable[..., _T], args: tuple, timeout: float) -> _T:
        loop = asyncio.get_running_loop()
        async with self._lock:
            try:
                return await loop.run_in_executor(self._wait_executor, self._run_once, fn, args, timeout)
            except multiprocessing.TimeoutError as exc:
                logger.error("OCR worker exceeded %ss; killed its subprocess", timeout)
                raise TimeoutError(f"OCR extraction exceeded {timeout}s") from exc


process_pool = _TerminableProcessPool()


class AppState:
    pool: asyncpg.Pool | None = None
    replica_pool: asyncpg.Pool | None = None
    redis: aioredis.Redis | None = None
    llm_client: AsyncOpenAI | None = None
    embedder: Embedder | None = None
    stt: SpeechToText | None = None
    tts: TextToSpeech | None = None
    cross_encoder: object | None = None
    poller_task: asyncio.Task | None = None

    def __init__(self) -> None:
        self.background_tasks: set[asyncio.Task] = set()


state = AppState()


async def get_pool() -> asyncpg.Pool:
    if state.pool is None:
        raise RuntimeError("Database pool not initialized")
    return state.pool


async def get_read_pool() -> asyncpg.Pool:
    """Read-only query path: use the replica pool when configured (spec 7.3),
    otherwise fall back to the primary pool."""
    if state.replica_pool is not None:
        return state.replica_pool
    return await get_pool()


async def get_redis() -> aioredis.Redis:
    if state.redis is None:
        raise RuntimeError("Redis not initialized")
    return state.redis


def get_llm_client() -> AsyncOpenAI:
    if state.llm_client is None:
        state.llm_client = AsyncOpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_BASE_URL,
        )
    return state.llm_client


def get_embedder() -> Embedder:
    if state.embedder is None:
        state.embedder = Embedder()
    return state.embedder


def get_stt() -> SpeechToText:
    if state.stt is None:
        state.stt = SpeechToText()
    return state.stt


def get_tts() -> TextToSpeech:
    if state.tts is None:
        state.tts = TextToSpeech()
    return state.tts


def get_cross_encoder():
    if not settings.CROSS_ENCODER_ENABLED:
        return None
    if state.cross_encoder is None:
        from src.retrieval.reranker import CrossEncoderReranker

        state.cross_encoder = CrossEncoderReranker(settings.CROSS_ENCODER_MODEL)
    return state.cross_encoder


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()


async def store_pages_and_blocks(
    pool: asyncpg.Pool,
    document_id: UUID,
    pages: list,
) -> None:
    async with pool.acquire() as conn, conn.transaction():
        # Reprocessing (e.g. after a worker was killed mid-pipeline and the
        # job was recovered) must not crash on rows a prior attempt already
        # committed here, so clear any existing rows for this document first.
        await conn.execute("DELETE FROM content_blocks WHERE document_id = $1", document_id)
        await conn.execute("DELETE FROM pages WHERE document_id = $1", document_id)
        for page in pages:
            page_id = await conn.fetchval(
                """
                    INSERT INTO pages (document_id, page_number, raw_text, ocr_confidence, ocr_engine)
                    VALUES ($1, $2, $3, $4, $5)
                    RETURNING page_id
                    """,
                document_id,
                page.page_number,
                page.raw_text,
                page.ocr_confidence,
                page.ocr_engine.value,
            )
            for block in page.content_blocks:
                await conn.execute(
                    """
                        INSERT INTO content_blocks
                            (block_id, page_id, document_id, block_type, content,
                             page_number, sequence_order, parent_heading, confidence)
                        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                        """,
                    block.block_id,
                    page_id,
                    document_id,
                    block.block_type.value,
                    block.content,
                    block.page_number,
                    block.sequence_order,
                    block.parent_heading,
                    block.confidence,
                )


async def _run_ocr_remote(document_id: UUID, file_path: Path) -> list:
    """Delegates the whole OCR/structuring/table+equation pipeline to the
    standalone ocr_service (see OCR_SERVICE_URL), which carries the heavy
    Surya/camelot/pix2tex memory footprint so this process doesn't have to."""
    import httpx

    from src.models.document import Page

    headers = {}
    if settings.OCR_SERVICE_API_KEY:
        headers["Authorization"] = f"Bearer {settings.OCR_SERVICE_API_KEY}"

    async with httpx.AsyncClient(timeout=settings.DOCUMENT_PROCESSING_TIMEOUT_SECONDS) as client:
        with open(file_path, "rb") as f:
            response = await client.post(
                f"{settings.OCR_SERVICE_URL.rstrip('/')}/v1/extract",
                files={"file": (file_path.name, f, "application/pdf")},
                data={"document_id": str(document_id)},
                headers=headers,
            )
        response.raise_for_status()
        body = response.json()
        return [Page.model_validate(p) for p in body["pages"]]


async def process_document(document_id: UUID, file_path: Path, pool: asyncpg.Pool) -> None:
    """Run the OCR/chunk/embed/index pipeline for an already-claimed document.

    The caller (the job queue in src.db / src.api.routes) is responsible for
    claiming the document (status -> 'processing', lease + attempts set)
    before calling this, and for recording the terminal outcome via
    complete_document/fail_document around this call.
    """
    try:
        if settings.OCR_SERVICE_URL:
            pages = await _run_ocr_remote(document_id, file_path)
        else:
            from src.ocr.extractor import extract_pdf
            from src.ocr.pipeline import enrich_tables_and_equations
            from src.ocr.structurer import structure_pages

            raw_pages = await extract_pdf(file_path, document_id)
            pages = await structure_pages(raw_pages, document_id)

            # In a subprocess like extraction: camelot and OpenCV would
            # otherwise stay resident in the API for the life of the process.
            pages = await process_pool.run(
                enrich_tables_and_equations,
                (pages, file_path),
                timeout=settings.DOCUMENT_PROCESSING_TIMEOUT_SECONDS,
            )

        await pool.execute(
            "UPDATE documents SET total_pages = $1 WHERE document_id = $2",
            len(pages),
            document_id,
        )

        from src.models.document import TextbookDocument
        from src.ocr.validator import validate_document

        filename = file_path.name
        doc_model = TextbookDocument(
            document_id=document_id,
            filename=filename,
            total_pages=len(pages),
            checksum_sha256="validated-in-pipeline",
            pages=pages,
        )
        valid, errors = validate_document(doc_model)
        if not valid:
            raise ValueError(f"Document validation failed: {'; '.join(errors)}")

        from src.models.document import ContentBlock

        all_blocks: list[ContentBlock] = []
        for page in pages:
            all_blocks.extend(page.content_blocks)

        if not all_blocks:
            # OCR (Surya unavailable, per-page timeout, or a genuinely blank/
            # 0-page PDF) can leave every page textless. Finishing as
            # 'completed' here would hand the student a textbook with
            # nothing retrievable and no sign anything went wrong — fail loud
            # instead (spec AI_TUTOR_CONSTRAINTS #10: disclose insufficient
            # evidence rather than fabricate).
            raise ValueError("No extractable text found in document (OCR produced no usable content)")

        await store_pages_and_blocks(pool, document_id, pages)

        from src.indexing.chunker import chunk_document
        from src.indexing.indexer import index_chunks

        chunks = await chunk_document(document_id, all_blocks)
        if not chunks:
            # Content blocks existed but none survived chunking (e.g. every
            # block was whitespace/noise) — same "nothing retrievable" failure
            # as the all_blocks check above, just caught one stage later.
            raise ValueError("Document produced zero searchable chunks after chunking")

        embedder = get_embedder()
        texts = [c.content for c in chunks]
        loop = asyncio.get_running_loop()
        embeddings = await loop.run_in_executor(
            thread_pool,
            embedder.embed_texts_sync,
            texts,
        )
        for i, chunk in enumerate(chunks):
            chunks[i] = chunk.model_copy(update={"embedding": embeddings[i]})
        indexed = await index_chunks(chunks, pool)
        if indexed == 0:
            raise ValueError("Document produced zero indexed chunks")

        from src.db import complete_document

        await complete_document(pool, document_id)
        logger.info("Document %s processed successfully", document_id)

    except Exception as exc:
        logger.exception("Document %s processing failed", document_id)

        from src.db import fail_document

        await fail_document(pool, document_id, str(exc))
        await pool.execute("DELETE FROM content_blocks WHERE document_id = $1", document_id)
        await pool.execute("DELETE FROM pages WHERE document_id = $1", document_id)
    finally:
        _preserve_pdf(file_path, document_id)


def _preserve_pdf(file_path: Path, document_id: UUID) -> None:
    storage_dir = Path(settings.PDF_STORAGE_DIR)
    storage_dir.mkdir(parents=True, exist_ok=True)
    dest = storage_dir / f"{document_id}.pdf"
    # Uploads are already written here before processing starts. Without this
    # check the "duplicate" removed below would be the only copy.
    if file_path.resolve() == dest.resolve():
        return
    try:
        if file_path.exists() and not dest.exists():
            import shutil

            shutil.move(str(file_path), str(dest))
            logger.info("Preserved PDF for doc %s at %s", document_id, dest)
        elif file_path.exists():
            file_path.unlink(missing_ok=True)
    except Exception:
        logger.warning("Failed to preserve PDF for doc %s", document_id, exc_info=True)
