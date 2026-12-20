import asyncio
import contextlib
import hashlib
import logging
import os
import shutil
import socket
import tempfile
import threading
from pathlib import Path
from uuid import UUID

import asyncpg
import redis.asyncio as aioredis
from fastapi import APIRouter, BackgroundTasks, FastAPI, File, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from prometheus_fastapi_instrumentator import Instrumentator

from src.api.deps import (
    get_cross_encoder,
    get_embedder,
    get_llm_client,
    get_read_pool,
    get_stt,
    get_tts,
    process_document,
    state,
    thread_pool,
)
from src.api.middleware import (
    ErrorHandlerMiddleware,
    RequestIdMiddleware,
    check_rate_limit,
    rate_limit_key,
)
from src.auth.dependencies import require_auth
from src.config import settings
from src.db import (
    claim_document,
    claim_next_document,
    create_pool,
    create_replica_pool,
    fail_document,
    heartbeat_document,
    run_migrations,
)
from src.models.query import QueryRequest, QueryResponse
from src.models.voice import TTSRequest
from src.voice.fallback import voice_response

logger = logging.getLogger(__name__)


def _image_to_pdf(image_bytes: bytes, ext: str) -> bytes:
    """Convert all frames in order, keeping one PDF page per frame."""
    import fitz

    with fitz.open(stream=image_bytes, filetype=ext.lstrip(".")) as image:
        if not 1 <= len(image) <= settings.MAX_PDF_PAGES:
            raise ValueError("Invalid image page count")
        return bytes(image.convert_to_pdf())


app = FastAPI(title="AI Tutor", version="1.0.0")

origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(ErrorHandlerMiddleware)
app.add_middleware(RequestIdMiddleware)

Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

from src.observability.tracing import setup_tracing  # noqa: E402

setup_tracing(app)

v1 = APIRouter(prefix="/v1")

MAX_OUTLINE_HEADINGS = 500
MAX_OUTLINE_TITLE_CHARS = 160

# Identifies this process as a job-queue worker/claimant. Unique per process
# (not just per host) so two gunicorn workers on the same box never look like
# the same claimant to heartbeat_document's worker_id check.
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"


def _warm_up() -> None:
    """Loads the question-answering modules (and their tokenizer) before the
    first student asks, rather than inside that student's request."""
    try:
        import src.retrieval.searcher
        import src.tutor.streamer  # noqa: F401
    except Exception:
        logger.warning("Warm-up failed; modules will load on first use", exc_info=True)


async def _warm_up_remote_services() -> None:
    """OCR, embedding and TTS each run as their own Render free-tier service
    (see render.yaml), which spins down after inactivity and takes up to
    ~60s to cold-start on its next request. Left alone, that cold start is
    only ever discovered lazily, mid-pipeline: an upload wakes OCR, then only
    once OCR finishes does it try embedding, then voice wakes TTS on its own
    first use later -- three ~60s waits stacked one after another instead of
    overlapping. Pinging every configured service's health check concurrently
    here, as soon as this process itself is up, overlaps those cold starts
    instead, regardless of what the first real request turns out to need."""
    import httpx

    targets = {
        "OCR": settings.OCR_SERVICE_URL,
        "embedding": settings.EMBEDDING_SERVICE_URL,
        "TTS": settings.TTS_SERVICE_URL,
    }

    async def ping(name: str, url: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                await client.get(f"{url.rstrip('/')}/health")
        except Exception:
            logger.warning("Warm-up ping to the %s service failed; it will cold-start on first use instead", name)

    await asyncio.gather(*(ping(name, url) for name, url in targets.items() if url))


@app.on_event("startup")
async def startup():
    from src.observability.logging import setup_logging

    setup_logging()
    state.pool = await create_pool()
    await run_migrations(state.pool)
    state.replica_pool = await create_replica_pool()
    state.redis = aioredis.from_url(settings.REDIS_URL)

    # The persistent job queue (src/db.py: documents rows double as jobs) is
    # driven by this one continuous poller rather than a startup-only scan:
    # it also picks up any job whose lease lapses later (a worker killed
    # mid-run), not just ones stuck at boot.
    state.poller_task = asyncio.create_task(_job_poller(state.pool))

    threading.Thread(target=_warm_up, daemon=True).start()
    warm_up_task = asyncio.create_task(_warm_up_remote_services())
    state.background_tasks.add(warm_up_task)
    warm_up_task.add_done_callback(state.background_tasks.discard)

    logger.info("Application started")


@app.on_event("shutdown")
async def shutdown():
    if state.poller_task:
        state.poller_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await state.poller_task
    if state.pool:
        await state.pool.close()
    if state.replica_pool:
        await state.replica_pool.close()
    if state.redis:
        await state.redis.close()


# ── Auth ────────────────────────────────────────────────


@v1.post("/auth/register", status_code=201)
async def register(request: Request):
    from pydantic import ValidationError

    from src.auth.models import RegisterRequest
    from src.auth.tokens import create_access_token, create_refresh_token

    pool = await _get_pool_or_503()
    try:
        body = RegisterRequest(**(await request.json()))
    except (ValidationError, ValueError, KeyError) as exc:
        return JSONResponse({"error": "validation_error", "message": str(exc)}, status_code=422)

    if not body.accepted_terms:
        return JSONResponse(
            {"error": "terms_not_accepted", "message": "You must accept the Terms of Service and Privacy Policy"},
            status_code=400,
        )

    from passlib.hash import bcrypt

    password_hash = bcrypt.hash(body.password)

    # Public self-registration is student-only: a client-supplied `role` of
    # "admin" or "institution" is never honoured here, regardless of what the
    # request body claims, or anyone could mint themselves an admin account.
    # Elevated roles must be granted out-of-band (direct DB/ops action).
    from src.auth.models import UserRole

    role = UserRole.STUDENT

    # No SELECT-then-INSERT: two concurrent registrations for the same email
    # could both pass a pre-check before either commits. Let the DB's own
    # UNIQUE(email) constraint be the single source of truth and catch its
    # violation, so the race resolves to one 201 and one 409 instead of a
    # possible double-insert or an unhandled 500.
    try:
        user_id = await pool.fetchval(
            """
            INSERT INTO users (email, password_hash, role, institution_id, accepted_terms_at)
            VALUES ($1, $2, $3, $4, now())
            RETURNING user_id
            """,
            body.email,
            password_hash,
            role.value,
            body.institution_id,
        )
    except asyncpg.UniqueViolationError:
        return JSONResponse({"error": "conflict", "message": "Email already registered"}, status_code=409)

    access = create_access_token(user_id, role.value)
    refresh = create_refresh_token(user_id)

    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer", "user_id": str(user_id)}


@v1.post("/auth/login")
async def login(request: Request):
    from pydantic import ValidationError

    from src.auth.models import LoginRequest
    from src.auth.tokens import create_access_token, create_refresh_token

    pool = await _get_pool_or_503()
    try:
        body = LoginRequest(**(await request.json()))
    except (ValidationError, ValueError, KeyError) as exc:
        return JSONResponse({"error": "validation_error", "message": str(exc)}, status_code=422)

    redis_client = await _get_redis_or_503()
    login_key = f"login_attempts:{body.email}"
    attempts = await redis_client.incr(login_key)
    if attempts == 1:
        await redis_client.expire(login_key, 900)
    if attempts > 10:
        return JSONResponse({"error": "rate_limited", "message": "Too many login attempts"}, status_code=429)

    row = await pool.fetchrow(
        "SELECT user_id, password_hash, role FROM users WHERE email = $1",
        body.email,
    )
    if not row:
        return JSONResponse({"error": "unauthorized", "message": "Invalid credentials"}, status_code=401)

    from passlib.hash import bcrypt

    if not bcrypt.verify(body.password, row["password_hash"]):
        return JSONResponse({"error": "unauthorized", "message": "Invalid credentials"}, status_code=401)

    access = create_access_token(row["user_id"], row["role"])
    refresh = create_refresh_token(row["user_id"])

    return {"access_token": access, "refresh_token": refresh, "token_type": "bearer", "user_id": str(row["user_id"])}


@v1.post("/auth/refresh")
async def refresh_token(request: Request):
    from src.auth.tokens import TOKEN_TYPE_REFRESH, create_access_token, decode_token

    body = await request.json()
    token = body.get("refresh_token", "")
    try:
        payload = decode_token(token)
        if payload.get("type") != TOKEN_TYPE_REFRESH:
            raise ValueError("Not a refresh token")
    except ValueError:
        return JSONResponse({"error": "unauthorized", "message": "Invalid refresh token"}, status_code=401)

    pool = await _get_pool_or_503()
    row = await pool.fetchrow("SELECT user_id, role FROM users WHERE user_id = $1", UUID(payload["sub"]))
    if not row:
        return JSONResponse({"error": "unauthorized", "message": "User not found"}, status_code=401)

    access = create_access_token(row["user_id"], row["role"])
    return {"access_token": access, "token_type": "bearer"}


@v1.get("/auth/me")
async def auth_me(request: Request):
    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user
    pool = await _get_pool_or_503()
    row = await pool.fetchrow(
        "SELECT user_id, email, role, institution_id, created_at FROM users WHERE user_id = $1",
        user.user_id,
    )
    if not row:
        return JSONResponse({"error": "not_found", "message": "User not found"}, status_code=404)
    return {
        "user_id": str(row["user_id"]),
        "email": row["email"],
        "role": row["role"],
        "institution_id": str(row["institution_id"]) if row["institution_id"] else None,
        "created_at": row["created_at"].isoformat(),
    }


@v1.get("/legal/terms")
async def terms_of_service():
    return {
        "title": "Terms of Service",
        "version": "1.0",
        "effective_date": "2026-12-01",
        "content": (
            "By using this service you agree to the following terms. "
            "This AI tutoring system is provided for educational purposes. "
            "You retain ownership of content you upload. "
            "We process your data solely to deliver the tutoring service. "
            "You must not upload content you do not have rights to. "
            "The service is provided as-is without warranty. "
            "We may suspend accounts that violate these terms."
        ),
    }


@v1.get("/legal/privacy")
async def privacy_policy():
    return {
        "title": "Privacy Policy",
        "version": "1.0",
        "effective_date": "2026-12-01",
        "content": (
            "We collect your email address and uploaded documents. "
            "Documents are processed for text extraction, chunking, and embedding. "
            "Configured inference services may process questions, textbook excerpts and voice requests. "
            "Conversation history is stored temporarily (2 hours) for session continuity. "
            "Query cache entries expire after 1 hour. "
            "This browser also saves conversations and evidence until cleared or signed out. You can delete your account in Settings. "
            "Voice data (audio uploads) is processed temporarily and not stored permanently."
        ),
        "data_collected": [
            "Email address (for authentication)",
            "Uploaded documents and images (for text extraction and tutoring)",
            "Query history (cached for 1 hour, session history for 2 hours)",
            "Voice recordings (temporary processing)",
        ],
        "retention": {
            "documents": "Until you delete them",
            "query_cache": "1 hour",
            "session_history": "2 hours",
            "account_data": "Until account deletion",
        },
    }


@v1.delete("/auth/account")
async def delete_account(request: Request):
    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user

    pool = await _get_pool_or_503()

    doc_ids = await pool.fetch(
        "SELECT document_id FROM documents WHERE owner_id = $1",
        user.user_id,
    )

    for row in doc_ids:
        pdf_path = Path(settings.PDF_STORAGE_DIR) / f"{row['document_id']}.pdf"
        pdf_path.unlink(missing_ok=True)

    await pool.execute("DELETE FROM documents WHERE owner_id = $1", user.user_id)
    await pool.execute("DELETE FROM users WHERE user_id = $1", user.user_id)

    redis_client = state.redis
    if redis_client is not None:
        for row in doc_ids:
            from src.tutor.cache import invalidate_document_cache
            from src.tutor.session import invalidate_document_sessions

            await invalidate_document_cache(redis_client, str(row["document_id"]))
            await invalidate_document_sessions(redis_client, row["document_id"])

    return Response(status_code=204)


# ── Health ───────────────────────────────────────────────


@v1.get("/health")
async def health():
    """Liveness/readiness probe for the hosting platform. Deliberately cheap:
    only checks the two dependencies needed to serve a request. Must never
    load STT/TTS/LLM models -- those are heavy, can download on first call, and
    a probe hit every few seconds must not be what triggers that (see
    /v1/health/deep for model diagnostics)."""
    components: dict[str, str] = {}

    try:
        if state.pool is None:
            raise RuntimeError("pool not initialized")
        await state.pool.fetchval("SELECT 1")
        components["database"] = "connected"
    except Exception:
        components["database"] = "unavailable"

    try:
        if state.redis is None:
            raise RuntimeError("redis not initialized")
        await state.redis.ping()
        components["redis"] = "connected"
    except Exception:
        components["redis"] = "unavailable"

    healthy = components["database"] == "connected" and components["redis"] == "connected"
    return JSONResponse(
        {"status": "healthy" if healthy else "unhealthy", "version": "1.0.0", "components": components},
        status_code=200 if healthy else 503,
    )


@v1.get("/health/deep")
async def health_deep():
    """Diagnostic endpoint for AI model/provider availability. Not used as the
    platform health check: loading STT/TTS here is intentional and can be slow
    or trigger a model download on first call."""
    loop = asyncio.get_running_loop()
    stt = get_stt()
    tts = get_tts()
    stt_available, tts_available = await asyncio.gather(
        loop.run_in_executor(thread_pool, lambda: stt.available),
        loop.run_in_executor(thread_pool, lambda: tts.available),
    )

    llm_status = "reachable"
    try:
        client = get_llm_client()
        await asyncio.wait_for(client.models.list(), timeout=5)
    except Exception:
        llm_status = "unreachable"

    return {
        "stt": "loaded" if stt_available else "unavailable",
        "tts": "loaded" if tts_available else "unavailable",
        "llm": llm_status,
    }


# ── Documents ────────────────────────────────────────────


async def _heartbeat_loop(document_id: UUID, pool: asyncpg.Pool, worker_id: str) -> None:
    """Periodically extends the lease of a job this worker holds, so the
    poller doesn't mistake a long-running document for one whose worker
    died. Cancelled by _process_with_timeout once processing finishes."""
    interval = max(5, settings.JOB_LEASE_SECONDS // 3)
    while True:
        await asyncio.sleep(interval)
        await heartbeat_document(pool, document_id, worker_id, settings.JOB_LEASE_SECONDS)


async def _process_with_timeout(
    document_id: UUID, tmp_path: Path, pool: asyncpg.Pool, worker_id: str = WORKER_ID
) -> None:
    """Runs the pipeline for a document this worker has already claimed
    (status='processing', lease held), keeping its lease alive meanwhile."""
    heartbeat_task = asyncio.create_task(_heartbeat_loop(document_id, pool, worker_id))
    try:
        await asyncio.wait_for(
            process_document(document_id, tmp_path, pool),
            timeout=settings.DOCUMENT_PROCESSING_TIMEOUT_SECONDS,
        )
    except TimeoutError:
        await fail_document(
            pool, document_id, f"Processing exceeded {settings.DOCUMENT_PROCESSING_TIMEOUT_SECONDS}s timeout"
        )
    finally:
        heartbeat_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await heartbeat_task


async def _job_poller(pool: asyncpg.Pool) -> None:
    """Continuously claims and runs claimable document-processing jobs:
    freshly-uploaded ones, and ones whose lease lapsed because the worker
    that held them died mid-run. This is the queue's automatic recovery --
    it keeps running for the life of the process, not just once at startup."""
    while True:
        try:
            document_id = await claim_next_document(pool, WORKER_ID, settings.JOB_LEASE_SECONDS)
            if document_id is None:
                await asyncio.sleep(settings.JOB_POLL_INTERVAL_SECONDS)
                continue

            pdf_path = Path(settings.PDF_STORAGE_DIR) / f"{document_id}.pdf"
            if not pdf_path.is_file():
                await fail_document(
                    pool,
                    document_id,
                    "Original PDF unavailable after restart; please re-upload",
                    permanent=True,
                )
                continue

            task = asyncio.create_task(_process_with_timeout(document_id, pdf_path, pool, WORKER_ID))
            state.background_tasks.add(task)
            task.add_done_callback(state.background_tasks.discard)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Job poller iteration failed")
            await asyncio.sleep(settings.JOB_POLL_INTERVAL_SECONDS)


@v1.post("/documents/upload", status_code=202)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
):
    pool = await _get_pool_or_503()
    redis_client = await _get_redis_or_503()

    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user
    owner_id = user.user_id

    allowed, retry_after = await check_rate_limit(
        redis_client, rate_limit_key(request, "upload"), settings.RATE_LIMIT_UPLOAD
    )
    if not allowed:
        return JSONResponse(
            {"error": "rate_limited", "message": "Too many uploads", "retry_after": retry_after},
            status_code=429,
        )

    ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".tiff", ".tif"}
    MAGIC_SIGNATURES = {
        b"%PDF-": ".pdf",
        b"\xff\xd8\xff": ".jpg",
        b"\x89PNG\r\n\x1a\n": ".png",
        b"II*\x00": ".tiff",
        b"MM\x00*": ".tiff",
    }

    ext = Path(file.filename or "").suffix.lower() if file.filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        return JSONResponse(
            {
                "error": "invalid_file",
                "message": f"Supported formats: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
            },
            status_code=400,
        )

    content = await file.read(settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024 + 1)
    if len(content) > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        return JSONResponse(
            {"error": "invalid_file", "message": f"File must be under {settings.MAX_UPLOAD_SIZE_MB}MB"},
            status_code=400,
        )

    detected_type = None
    for magic, ftype in MAGIC_SIGNATURES.items():
        if content.startswith(magic):
            detected_type = ftype
            break
    if detected_type is None:
        return JSONResponse(
            {"error": "invalid_file", "message": "File content does not match a supported format"}, status_code=400
        )

    EXT_FAMILY = {".pdf": ".pdf", ".jpg": ".jpg", ".jpeg": ".jpg", ".png": ".png", ".tiff": ".tiff", ".tif": ".tiff"}
    if EXT_FAMILY[ext] != detected_type:
        return JSONResponse(
            {"error": "invalid_file", "message": "File extension does not match file content"}, status_code=400
        )

    is_image = detected_type in {".jpg", ".png", ".tiff"}

    checksum = hashlib.sha256(content).hexdigest()

    # Dedup is scoped per-owner, not global: a global UNIQUE on checksum would
    # let one user's upload collide with (and leak the document_id/status of)
    # a different user's document with identical bytes.
    existing = await pool.fetchrow(
        "SELECT document_id, processing_status FROM documents WHERE owner_id = $1 AND checksum_sha256 = $2",
        owner_id,
        checksum,
    )
    if existing and existing["processing_status"] != "failed":
        return JSONResponse(
            {
                "document_id": str(existing["document_id"]),
                "status": existing["processing_status"],
                "message": "Document already processed",
            },
            status_code=409,
        )

    if is_image:
        try:
            content = await asyncio.to_thread(_image_to_pdf, content, detected_type)
        except (ValueError, RuntimeError):
            return JSONResponse({"error": "invalid_file", "message": "Cannot decode image"}, status_code=400)

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    tmp.write(content)
    tmp.close()
    tmp_path = Path(tmp.name)

    if existing:
        # A prior attempt at this same file failed: retry it under the same
        # document_id instead of leaving it stuck, resetting its retry budget.
        document_id = existing["document_id"]
        await pool.execute(
            """
            UPDATE documents
            SET processing_status = 'pending', attempts = 0, error_message = NULL, filename = $1
            WHERE document_id = $2
            """,
            file.filename,
            document_id,
        )
    else:
        document_id = await pool.fetchval(
            """
            INSERT INTO documents (filename, checksum_sha256, schema_version, owner_id)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (owner_id, checksum_sha256) DO NOTHING
            RETURNING document_id
            """,
            file.filename,
            checksum,
            settings.SCHEMA_VERSION,
            owner_id,
        )

        if document_id is None:
            tmp_path.unlink(missing_ok=True)
            duplicate = await pool.fetchrow(
                "SELECT document_id, processing_status FROM documents WHERE owner_id=$1 AND checksum_sha256=$2",
                owner_id,
                checksum,
            )
            if duplicate:
                return JSONResponse(
                    {"document_id": str(duplicate["document_id"]), "status": duplicate["processing_status"]},
                    status_code=409,
                )
            return JSONResponse({"message": "Upload changed. Please retry."}, status_code=409)

    # Persist to durable storage *before* scheduling processing, not only on
    # success/failure cleanup: a background task killed mid-run (OOM, deploy
    # restart) must still leave the PDF on disk so the job queue can find it
    # and reschedule it, instead of leaving the document stuck forever.
    storage_dir = Path(settings.PDF_STORAGE_DIR)
    storage_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = storage_dir / f"{document_id}.pdf"
    shutil.move(str(tmp_path), str(pdf_path))

    claimed = await claim_document(pool, document_id, WORKER_ID, settings.JOB_LEASE_SECONDS)
    if not claimed:
        logger.warning("Could not claim freshly created document %s; poller will pick it up", document_id)
    elif settings.PROCESS_DOCUMENT_INLINE:
        # Test/dev shortcut: await inline so tests see the final status
        # synchronously, no background task in flight after the request returns.
        await _process_with_timeout(document_id, pdf_path, pool, WORKER_ID)
    else:
        background_tasks.add_task(_process_with_timeout, document_id, pdf_path, pool, WORKER_ID)

    return {
        "document_id": str(document_id),
        "status": "pending",
        "status_url": f"/v1/documents/{document_id}/status",
    }


@v1.get("/documents/{document_id}/status")
async def document_status(document_id: UUID, request: Request):
    # Primary, not the replica: a client typically polls this right after
    # upload, and replication lag could otherwise make a just-inserted
    # document (and its true owner_id) briefly invisible -- a false 404, or
    # worse, a stale owner_id check letting the wrong read through.
    pool = await _get_pool_or_503()

    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user
    row = await pool.fetchrow(
        """
        SELECT d.document_id, d.processing_status, d.total_pages, d.error_message,
               d.upload_timestamp, d.owner_id,
               (SELECT count(*) FROM chunks c WHERE c.document_id = d.document_id) as chunks_count,
               (SELECT count(*) FROM pages p
                WHERE p.document_id = d.document_id AND p.ocr_confidence < $2) as low_confidence_pages
        FROM documents d WHERE d.document_id = $1
        """,
        document_id,
        settings.LOW_CONFIDENCE_OCR_THRESHOLD,
    )
    if not row:
        return JSONResponse({"error": "not_found", "message": "Document not found"}, status_code=404)

    if row["owner_id"] and row["owner_id"] != user.user_id:
        return JSONResponse({"error": "forbidden", "message": "Not your document"}, status_code=403)

    return {
        "document_id": str(row["document_id"]),
        "status": row["processing_status"],
        "total_pages": row["total_pages"],
        "chunks_count": row["chunks_count"],
        # Surfaces pages OCR itself was unsure about -- AI_TUTOR_CONSTRAINTS
        # #10 (disclose insufficient evidence) extends to telling the student
        # which pages' extracted text may simply be wrong, not just which
        # pages exist.
        "low_confidence_pages": row["low_confidence_pages"],
        "error_message": row["error_message"],
        "created_at": row["upload_timestamp"].isoformat(),
    }


@v1.get("/documents/{document_id}/outline")
async def document_outline(document_id: UUID, request: Request):
    """Headings detected during structuring, in reading order, for textbook
    navigation. Empty when the document has no recognisable headings."""
    pool = await _get_pool_or_503()

    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user

    row = await pool.fetchrow("SELECT filename, owner_id FROM documents WHERE document_id = $1", document_id)
    if not row:
        return JSONResponse({"error": "not_found", "message": "Document not found"}, status_code=404)
    if row["owner_id"] and row["owner_id"] != user.user_id:
        return JSONResponse({"error": "forbidden", "message": "Not your document"}, status_code=403)

    headings = await pool.fetch(
        """SELECT block_id, content, page_number FROM content_blocks
           WHERE document_id = $1 AND block_type = 'heading'
           ORDER BY page_number, sequence_order LIMIT $2""",
        document_id,
        MAX_OUTLINE_HEADINGS,
    )
    return {
        "document_id": str(document_id),
        "filename": row["filename"],
        "headings": [
            # A heading block can carry the text that follows it; its first line
            # is the title.
            {
                "block_id": str(h["block_id"]),
                "title": h["content"].strip().partition("\n")[0][:MAX_OUTLINE_TITLE_CHARS],
                "page_number": h["page_number"],
            }
            for h in headings
        ],
    }


@v1.get("/documents/{document_id}/file")
async def document_file(document_id: UUID, request: Request):
    """Serves the original PDF so a clicked citation can jump straight to its
    page (browsers' built-in PDF viewers honour a #page=N URL fragment)."""
    pool = await _get_pool_or_503()

    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user

    row = await pool.fetchrow("SELECT owner_id FROM documents WHERE document_id = $1", document_id)
    if not row:
        return JSONResponse({"error": "not_found", "message": "Document not found"}, status_code=404)
    if row["owner_id"] and row["owner_id"] != user.user_id:
        return JSONResponse({"error": "forbidden", "message": "Not your document"}, status_code=403)

    pdf_path = Path(settings.PDF_STORAGE_DIR) / f"{document_id}.pdf"
    if not pdf_path.is_file():
        return JSONResponse({"error": "not_found", "message": "PDF file not available"}, status_code=404)

    return Response(content=pdf_path.read_bytes(), media_type="application/pdf")


@v1.get("/documents")
async def list_documents(request: Request):
    # Primary: this filters by owner_id, and a user listing their documents
    # right after uploading one should see it, not a replication-lagged view.
    pool = await _get_pool_or_503()
    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user

    rows = await pool.fetch(
        """SELECT document_id, filename, processing_status, total_pages, upload_timestamp
           FROM documents
           WHERE owner_id = $1 OR owner_id IS NULL
           ORDER BY upload_timestamp DESC""",
        user.user_id,
    )

    return {
        "documents": [
            {
                "document_id": str(r["document_id"]),
                "filename": r["filename"],
                "status": r["processing_status"],
                "total_pages": r["total_pages"],
                "created_at": r["upload_timestamp"].isoformat(),
            }
            for r in rows
        ]
    }


@v1.delete("/documents/{document_id}", status_code=204)
async def delete_document(document_id: UUID, request: Request):
    pool = await _get_pool_or_503()
    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user

    result = await pool.execute(
        "DELETE FROM documents WHERE document_id = $1 AND (owner_id = $2 OR owner_id IS NULL)",
        document_id,
        user.user_id,
    )

    if result == "DELETE 0":
        return JSONResponse({"error": "not_found", "message": "Document not found"}, status_code=404)

    # The DELETE above cascades to pages/content_blocks/chunks (and so their
    # embeddings) at the DB level, but the PDF on disk and Redis state are
    # outside that transaction and need their own cleanup.
    pdf_path = Path(settings.PDF_STORAGE_DIR) / f"{document_id}.pdf"
    pdf_path.unlink(missing_ok=True)

    redis_client = state.redis
    if redis_client is not None:
        from src.tutor.cache import invalidate_document_cache
        from src.tutor.session import invalidate_document_sessions

        await invalidate_document_cache(redis_client, str(document_id))
        await invalidate_document_sessions(redis_client, document_id)

    return Response(status_code=204)


# ── Query ────────────────────────────────────────────────


@v1.post("/query")
async def query_textbook(request: Request, body: QueryRequest):
    pool = await get_read_pool()
    redis_client = await _get_redis_or_503()

    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user

    allowed, retry_after = await check_rate_limit(
        redis_client, rate_limit_key(request, "query"), settings.RATE_LIMIT_QUERIES
    )
    if not allowed:
        return JSONResponse(
            {"error": "rate_limited", "message": "Too many requests", "retry_after": retry_after},
            status_code=429,
        )

    doc = await pool.fetchrow(
        "SELECT processing_status, owner_id FROM documents WHERE document_id = $1",
        body.document_id,
    )
    if not doc:
        return JSONResponse({"error": "document_not_found", "message": "Document not found"}, status_code=404)
    if doc["processing_status"] != "completed":
        return JSONResponse(
            {"error": "document_not_found", "message": "Document not yet processed"},
            status_code=404,
        )

    if doc["owner_id"] and doc["owner_id"] != user.user_id:
        return JSONResponse({"error": "forbidden", "message": "Not your document"}, status_code=403)

    from src.tutor.cache import get_cached_response, set_cached_response

    doc_id_str = str(body.document_id)
    if not body.session_id:
        cached = await get_cached_response(
            redis_client,
            doc_id_str,
            body.query,
            body.learning_level or "default",
            f"v2-{body.mode or 'answer'}-{body.top_k}",
        )
        if cached:
            return cached

    from src.tutor.responder import generate_response
    from src.tutor.session import get_session_history, store_exchange

    history: list[dict[str, str]] = []
    if body.session_id:
        history = await get_session_history(redis_client, user.user_id, body.document_id, body.session_id)

    retrieval_query = body.query
    if history:
        from src.tutor.rewriter import rewrite_follow_up

        llm_client = get_llm_client()
        retrieval_query = await rewrite_follow_up(body.query, history, llm_client)

    from src.retrieval.searcher import retrieve_for_query

    embedder = get_embedder()
    cross_encoder = get_cross_encoder()
    llm_client = get_llm_client()
    chunks = await retrieve_for_query(
        retrieval_query,
        body.document_id,
        pool,
        embedder,
        llm_client,
        body.top_k,
        cross_encoder=cross_encoder,
    )

    if not chunks:
        return QueryResponse.no_evidence(body.mode).model_dump()

    try:
        llm_client = get_llm_client()
        response = await generate_response(
            body.query,
            chunks,
            llm_client,
            history,
            learning_level=body.learning_level,
            mode=body.mode,
            redis_client=redis_client,
        )
        resp_dict = response.model_dump()

        if body.session_id:
            await store_exchange(
                redis_client, user.user_id, body.document_id, body.session_id, body.query, response.answer
            )
        else:
            await set_cached_response(
                redis_client,
                doc_id_str,
                body.query,
                resp_dict,
                body.learning_level or "default",
                f"v2-{body.mode or 'answer'}-{body.top_k}",
            )

        return resp_dict
    except Exception:
        logger.exception("LLM call failed for query")
        return JSONResponse(
            {"error": "llm_unavailable", "message": "LLM service temporarily unavailable"}, status_code=503
        )


# ── XAI Inspection ────────────────────────────────────────


@v1.post("/query/inspect")
async def query_inspect(request: Request, body: QueryRequest):
    """Returns retrieval scores, OCR confidence warnings, claim verifications,
    and strategy selection rationale for a query -- the XAI inspection panel."""
    pool = await get_read_pool()
    redis_client = await _get_redis_or_503()

    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user

    allowed, retry_after = await check_rate_limit(
        redis_client, rate_limit_key(request, "query_inspect"), settings.RATE_LIMIT_QUERIES
    )
    if not allowed:
        return JSONResponse(
            {"error": "rate_limited", "message": "Too many requests", "retry_after": retry_after},
            status_code=429,
        )

    doc = await pool.fetchrow(
        "SELECT processing_status, owner_id FROM documents WHERE document_id = $1",
        body.document_id,
    )
    if not doc or doc["processing_status"] != "completed":
        return JSONResponse(
            {"error": "document_not_found", "message": "Document not found or not processed"}, status_code=404
        )
    if doc["owner_id"] and doc["owner_id"] != user.user_id:
        return JSONResponse({"error": "forbidden", "message": "Not your document"}, status_code=403)

    from src.retrieval.searcher import retrieve_for_query

    embedder = get_embedder()
    cross_encoder = get_cross_encoder()
    llm_client = get_llm_client()
    chunks = await retrieve_for_query(
        body.query, body.document_id, pool, embedder, llm_client, body.top_k, cross_encoder=cross_encoder
    )

    from src.tutor.inspection import scores_for, warnings_for

    scores = scores_for(chunks)
    ocr_warnings = warnings_for(chunks)
    strategy = chunks[0].retrieval_strategy if chunks else "hybrid"

    return {
        "retrieval_strategy": strategy,
        "retrieval_scores": [s.model_dump() for s in scores],
        "ocr_confidence_warnings": ocr_warnings,
        "chunks_inspected": len(chunks),
        "source_evidence": [
            {
                "chunk_id": str(c.chunk_id),
                "pages": c.source_pages,
                "heading": c.parent_heading,
                "semantic_score": round(c.semantic_score, 4),
                "keyword_score": round(c.keyword_score, 4),
                "rrf_score": round(c.rrf_score, 4),
                "cross_encoder_score": round(c.cross_encoder_score, 4),
                "ocr_confidence": round(c.ocr_confidence, 2) if c.ocr_confidence is not None else None,
                "content_preview": c.content[:200],
            }
            for c in chunks
        ],
    }


# ── Streaming Query ────────────────────────────────────────


@v1.post("/query/stream")
async def query_stream(request: Request, body: QueryRequest):
    pool = await get_read_pool()
    redis_client = await _get_redis_or_503()

    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user

    allowed, retry_after = await check_rate_limit(
        redis_client, rate_limit_key(request, "query"), settings.RATE_LIMIT_QUERIES
    )
    if not allowed:
        return JSONResponse(
            {"error": "rate_limited", "message": "Too many requests", "retry_after": retry_after},
            status_code=429,
        )

    doc = await pool.fetchrow(
        "SELECT processing_status, owner_id FROM documents WHERE document_id = $1",
        body.document_id,
    )
    if not doc:
        return JSONResponse({"error": "document_not_found", "message": "Document not found"}, status_code=404)
    if doc["processing_status"] != "completed":
        return JSONResponse({"error": "document_not_found", "message": "Document not yet processed"}, status_code=404)

    if doc["owner_id"] and doc["owner_id"] != user.user_id:
        return JSONResponse({"error": "forbidden", "message": "Not your document"}, status_code=403)

    from src.tutor.session import get_session_history

    history: list[dict[str, str]] = []
    if body.session_id:
        history = await get_session_history(redis_client, user.user_id, body.document_id, body.session_id)

    retrieval_query = body.query
    if history:
        from src.tutor.rewriter import rewrite_follow_up

        llm_client = get_llm_client()
        retrieval_query = await rewrite_follow_up(body.query, history, llm_client)

    from src.retrieval.searcher import retrieve_for_query

    embedder = get_embedder()
    cross_encoder = get_cross_encoder()
    llm_client_for_retrieval = get_llm_client()

    async def event_generator():
        yield "event: retrieval_start\ndata: {}\n\n"

        try:
            chunks = await retrieve_for_query(
                retrieval_query,
                body.document_id,
                pool,
                embedder,
                llm_client_for_retrieval,
                body.top_k,
                cross_encoder=cross_encoder,
            )
        except Exception:
            # Headers are already sent, so the only way left to report this is
            # in-band; otherwise the client sees a stream that just stops.
            logger.exception("Retrieval failed for streaming query")
            yield 'event: error\ndata: {"message": "Could not search this textbook. Please try again."}\n\n'
            return

        from src.tutor.streamer import stream_response

        llm_client = get_llm_client()
        async for event in stream_response(
            body.query,
            chunks,
            llm_client,
            history,
            redis_client=redis_client,
            user_id=user.user_id,
            document_id=body.document_id,
            session_id=body.session_id,
            learning_level=body.learning_level,
            mode=body.mode,
        ):
            yield event

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        # Stops intermediary proxies from buffering the whole answer.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Voice ────────────────────────────────────────────────


@v1.post("/voice/transcribe")
async def transcribe_audio(
    request: Request,
    audio: UploadFile = File(...),
    language: str = Form(default=""),
):
    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user

    redis_client = await _get_redis_or_503()
    allowed, retry_after = await check_rate_limit(
        redis_client, rate_limit_key(request, "transcribe"), settings.RATE_LIMIT_VOICE
    )
    if not allowed:
        return JSONResponse(
            {"error": "rate_limited", "message": "Too many requests", "retry_after": retry_after},
            status_code=429,
        )

    stt = get_stt()
    # .available loads (and may download) the model, so keep it off the loop.
    if not await asyncio.get_running_loop().run_in_executor(thread_pool, lambda: stt.available):
        return JSONResponse(
            {"error": "stt_unavailable", "message": "Speech-to-text service unavailable"}, status_code=503
        )

    content = await audio.read()
    if len(content) > 25 * 1024 * 1024:
        return JSONResponse({"error": "invalid_audio", "message": "Audio file exceeds 25MB limit"}, status_code=400)

    suffix = Path(audio.filename or "audio.wav").suffix
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp.write(content)
    tmp.close()
    tmp_path = Path(tmp.name)

    try:
        result = await stt.transcribe(tmp_path)
        return {
            "text": result.text,
            "language": result.language,
            "confidence": result.confidence,
            "duration_seconds": result.duration_seconds,
        }
    except ValueError as e:
        return JSONResponse({"error": "invalid_audio", "message": str(e)}, status_code=400)
    except Exception:
        logger.exception("STT transcription failed")
        return JSONResponse({"error": "stt_unavailable", "message": "Transcription failed"}, status_code=503)
    finally:
        tmp_path.unlink(missing_ok=True)


@v1.post("/voice/synthesize")
async def synthesize_speech(request: Request, body: TTSRequest):
    user = require_auth(request)
    if isinstance(user, JSONResponse):
        return user

    redis_client = await _get_redis_or_503()
    allowed, retry_after = await check_rate_limit(
        redis_client, rate_limit_key(request, "synthesize"), settings.RATE_LIMIT_VOICE
    )
    if not allowed:
        return JSONResponse(
            {"error": "rate_limited", "message": "Too many requests", "retry_after": retry_after},
            status_code=429,
        )

    tts = get_tts()
    vr = await voice_response(body.text, tts, request.is_disconnected)

    if vr.audio is not None:
        return Response(content=vr.audio, media_type="audio/wav")

    return {"text": vr.text, "audio": None, "message": "Text-to-speech currently unavailable"}


# ── Mount v1 router ─────────────────────────────────────

app.include_router(v1)


# ── Legacy redirects (unversioned → /v1/) ───────────────


@app.get("/health")
async def health_legacy():
    return JSONResponse(
        {"message": "Use /v1/health", "redirect": "/v1/health"},
        status_code=301,
        headers={"Location": "/v1/health"},
    )


# ── Helpers ──────────────────────────────────────────────


async def _get_pool_or_503() -> asyncpg.Pool:
    if state.pool is None:
        raise RuntimeError("Database pool not initialized")
    return state.pool


async def _get_redis_or_503() -> aioredis.Redis:
    if state.redis is None:
        raise RuntimeError("Redis not initialized")
    return state.redis
