# ADR-021: Revert Celery to FastAPI BackgroundTasks for Free-Tier Deployment

## Status
Accepted

## Context
ADR-020 introduced Celery (with Redis as broker) replacing the BackgroundTasks
approach from ADR-005, running the consumer as a separate `aitutor-worker`
service (`render.yaml`, `docker-compose.yml`). ADR-020's own "Known gaps"
section flagged that this was never pip-installed or exercised against a live
PDF/Postgres/Redis stack before deploy.

First real end-to-end upload test against the deployed instance
(`aitutor.parshvi.tech`) surfaced the gap: the web service enqueued the task
and returned 202 normally, but the document stayed at `processing_status =
'pending'` indefinitely. The Upstash Redis broker held zero keys -- the worker
service was never actually consuming jobs. Render's free tier has no
background-worker instance type (worker services require a paid plan /
billing on file), so `aitutor-worker` could not be deployed, and the queued
tasks had nowhere to go.

## Decision
Drop Celery and the separate worker service entirely. Revert to ADR-005's
original design: `BackgroundTasks.add_task()` runs `process_document()` in
the same process, on the same event loop, after the response is returned.
Single web service, no broker, no second dyno.

`CELERY_EAGER` is renamed `PROCESS_DOCUMENT_INLINE` (same semantics: `true`
awaits processing before responding, used by tests for deterministic
results; `false` schedules it as a background task, used in deployment).

## Consequences
- **Positive**: Works on Render's free tier with zero extra services or
  billing. Removes `celery[redis]` dependency and all worker-specific
  deployment config.
- **Negative**: Same trade-offs ADR-005 already accepted -- no worker
  isolation (OCR runs in the API process), no built-in retry on crash, job
  lost if the dyno restarts mid-processing. `reset_stale_processing()`
  (`src/db.py`, run at startup) already mitigates the crash case by
  resetting stuck `processing` rows back to `pending`.
- **Risk**: A single free-tier instance (512MB RAM, per ADR-019) now runs
  both API traffic and OCR/embedding in the same process. A large PDF upload
  can still starve concurrent requests under the GIL during the
  CPU-bound OCR step, same constraint ADR-019/ADR-010 already size for.
- Revisit Celery (or any separate worker) only if the project moves off the
  free tier.
