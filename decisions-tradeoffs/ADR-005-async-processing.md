# ADR-005: Async PDF Processing

## Status
Superseded by ADR-020, then ADR-021 (reverted to this approach)

## Context
PDF processing (OCR, structuring, chunking, embedding) takes minutes for large textbooks. Cannot block the HTTP request thread.

## Decision
FastAPI BackgroundTasks, Redis for job status tracking. No Celery. API returns 202 with document_id, client polls status endpoint.

## Alternatives Considered
- **Celery, RabbitMQ/Redis**: Production-grade task queue. But adds Celery worker process, broker configuration, result backend. Overkill for single-student system.
- **Synchronous processing**: Block until done. Terrible UX for 500-page PDFs (5 min wait on HTTP request). Connection timeouts.
- **WebSocket status updates**: Real-time progress. But adds WebSocket infrastructure, connection management, reconnection logic.

## Consequences
- **Positive**: Simple. No extra services (Redis already used for rate limiting). No Celery configuration. Status polling is stateless and cacheable.
- **Negative**: Polling is less efficient than WebSocket push. BackgroundTasks run in same process (no worker isolation). No retry mechanism built-in.
- **Risk**: If app crashes during processing, job is lost. No automatic retry.
- **Mitigation**: On startup, check for documents with status = "processing" and reset to "pending" for reprocessing. Assessment is single-student, so retry by re-upload is acceptable. Can add Celery later if needed.
