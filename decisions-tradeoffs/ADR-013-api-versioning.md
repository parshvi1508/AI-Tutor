# ADR-013: URL-Prefix API Versioning (/v1/)

**Status:** Accepted  
**Date:** 2026-12-18

## Context
No API versioning meant breaking changes hit all clients. Assessment notes this as a gap.

## Decision
All endpoints under `/v1/` prefix using FastAPI `APIRouter(prefix="/v1")`.

## Alternatives Considered
1. **Header-based versioning** (`Accept: application/vnd.tutor.v1+json`) -- harder to test, harder for browser
2. **Query param** (`?version=1`) -- pollutes URLs, easy to forget
3. **URL prefix (chosen)** -- obvious, standard, easy to route

## Consequences
- All endpoints moved from `@app.get("/health")` to `@v1.get("/health")`
- Frontend updated from `/documents` to `/v1/documents`
- Tests updated to `/v1/` paths
- Future breaking changes get `/v2/` router alongside `/v1/`
