# ADR-019: Gunicorn with Uvicorn Workers for Production

**Status:** Accepted  
**Date:** 2026-12-18

## Context
Single-process uvicorn can't utilize multiple CPU cores. Under load, one slow OCR request blocks all other requests in that process.

## Decision
Production deployment uses `gunicorn -w 2 -k uvicorn.workers.UvicornWorker`.

## Rationale
- 2 workers = 2 independent Python processes, each with own event loop
- Each worker handles async requests independently
- If one worker is busy with OCR (process pool), others serve queries
- 2 workers chosen for Render Starter tier (512MB RAM) -- each worker + models ~200MB

## Scaling Path
- Render Standard ($25/mo, 2GB RAM) → 4 workers
- Beyond 4 workers: separate embedding service, Celery for OCR
- Redis-based session/cache already shared across workers

## Consequences
- Dockerfile CMD changed to gunicorn
- Each worker loads own embedding model (~90MB each)
- ProcessPoolExecutor is per-worker (2 OCR processes per worker)
- Dev mode still uses `uvicorn` directly for reload support
