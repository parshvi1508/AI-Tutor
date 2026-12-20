# ADR-010: Separate Process Pool (OCR) and Thread Pool (Embedding/Voice)

**Status:** Accepted  
**Date:** 2026-12-18

## Context
OCR (Surya) is CPU-bound with heavy model inference. Embedding (sentence-transformers) is CPU-bound but lighter. Voice (Whisper STT, Kokoro TTS) is CPU-bound. All were running on the event loop, blocking async request handling.

## Decision
- `ProcessPoolExecutor(max_workers=2)` for OCR -- true parallelism, separate memory space
- `ThreadPoolExecutor(max_workers=4)` for embedding, STT, TTS -- shared memory, lower overhead

## Rationale
- OCR loads ~500MB models per process -- process pool isolates memory, prevents GIL contention on heavy NumPy ops
- Embedding model is ~90MB, fine in threads with GIL (mostly C extension math)
- STT/TTS are sporadic, short-lived -- thread pool sufficient, avoids process spawn overhead
- 2 OCR workers = handle concurrent uploads without memory explosion
- 4 threads = handle concurrent queries, voice requests

## Alternatives Considered
1. **All in process pool** -- too much memory (each process loads all models)
2. **All in thread pool** -- OCR starves other work under GIL
3. **Celery** -- overkill for current scale, adds Redis broker dependency complexity

## Consequences
- `src/api/deps.py` -- `process_pool` and `thread_pool` as module globals
- `extract_pdf()` → `loop.run_in_executor(process_pool, extract_pdf_sync, ...)`
- `embed_texts_sync()` → `loop.run_in_executor(thread_pool, ...)`
- `stt.transcribe()` and `tts.synthesize()` → `loop.run_in_executor(thread_pool, ...)`
- Surya models cached per-process via `_surya_models` global (loaded once per worker)
