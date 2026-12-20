# ADR-020: V2 Comprehensive Upgrade -- Implementation Notes

**Status:** Accepted
**Date:** 2026-12-19

## Context
Implements the Phase 2/3 items from `specs/v2_comprehensive_upgrade.md`: embedding
model upgrade, HyDE + multi-hop retrieval, OTel tracing, Celery task queue, OCR
preprocessing/table/equation extraction, pgBouncer + read replicas + Locust, and the
remaining test files. Recorded here are the concrete decisions and known gaps.

## Decisions

1. **Embedding model upgrade (ADR-017 follow-through).** Switched default
   `EMBEDDING_MODEL` to `intfloat/e5-base-v2` (768d). `Embedder` now prefixes
   text with `query: ` / `passage: ` per e5's asymmetric training scheme.
   Migration `004_embedding_dim_upgrade.sql` clears existing embeddings and
   widens the column; `python -m src.indexing.reembed --all` must be run once
   after deploying to repopulate them. No re-embed was run against a live DB
   in this change -- only unit-level prefixing logic was verified.

2. **HyDE / multi-hop live in `src/retrieval/query_expansion.py`**, wired
   through a new `retrieve_for_query` orchestrator in `searcher.py` that
   `routes.py` now calls instead of `hybrid_search` directly. Both LLM calls
   (sub-query split, hypothetical passage) fail open to the original query on
   any error, consistent with AI_TUTOR_CONSTRAINTS #10 (disclose, don't break).

3. **OTel tracing** (`src/observability/tracing.py`) always creates a
   `TracerProvider` and instruments FastAPI; it only attaches an OTLP exporter
   when `OTEL_EXPORTER_OTLP_ENDPOINT` is set, so spans are harmless no-ops in
   dev. Manual spans added at the three boundaries the spec calls out:
   query embedding, hybrid retrieval (+ cross-encoder rerank), and LLM
   generation.

4. **Celery replaces `BackgroundTasks`** for `/v1/documents/upload`
   (`src/worker.py`), with 3 retries / exponential backoff. Because a sync
   Celery task cannot call `asyncio.run()` from inside an already-running
   event loop, tests and local dev set `CELERY_EAGER=true`, which makes the
   route `await process_document(...)` inline instead of enqueuing -- this
   preserves every existing test's synchronous assumptions without faking
   Celery itself. Production (`docker-compose.yml`'s `worker` service) runs
   the real queue.

5. **pgBouncer** sits in front of Postgres in `docker-compose.yml`
   (`POOL_MODE=transaction`). `asyncpg` pools now set `statement_cache_size=0`
   unconditionally -- required under transaction pooling, and harmless
   without it. **Read replicas** are config-only (`DATABASE_URL_REPLICA`) via
   `get_read_pool()`; no real streaming replica is wired up in
   docker-compose (that needs real WAL replication, out of scope for a local
   compose stack), so this is wiring + a documented seam, not a tested
   replica.

6. **OCR preprocessing** (`src/ocr/preprocess.py`: deskew/denoise/Otsu) runs
   before Surya OCR on scanned pages. **Table extraction**
   (`src/ocr/tables.py`, camelot) only applies to text-layer pages -- scanned
   pages keep the existing bbox-grid heuristic rather than inventing table
   structure from OCR text with no reliable grid signal. **Equation LaTeX**
   (`src/ocr/equations.py`, pix2tex) is a large optional dependency; it's
   lazily imported and degrades to the existing heuristic equation text when
   absent. TTS strips `[LaTeX: ...]` markers to a spoken "an equation" per
   spec 5.3.

## Known gaps / not verified in this change
- `opencv-python-headless`, `camelot-py`, and `celery[redis]` were added to
  `requirements.txt` but not `pip install`-ed or exercised against a live
  PDF/Postgres/Redis in this session (no network access / running services).
  `pix2tex` is intentionally left out of `requirements.txt` (commented) given
  its size; install it manually to enable LaTeX extraction.
- Load testing (`locustfile.py`) was written but not run against a live
  deployment.
- No real Postgres streaming replica was provisioned or tested.
