# ADR-016: Soft Multi-Tenancy via Owner ID on Documents

**Status:** Accepted  
**Date:** 2026-12-18

## Context
Privacy is critical: "Do not expose one student's uploaded content or history to another student." Without isolation, all documents visible to all users.

## Decision
- `owner_id UUID` column on `documents` table (FK → `users`)
- `institution_id UUID` column for future institution-level sharing
- All document queries filter by `owner_id = $current_user OR owner_id IS NULL`
- Auth is gracefully optional -- unauthenticated users see unowned documents

## Alternatives Considered
1. **Row-Level Security (RLS)** -- Postgres feature, but requires passing user context through connection, complex with connection pooling
2. **Separate schemas per tenant** -- overkill, expensive migrations
3. **Application-level filtering (chosen)** -- simple, explicit, easy to audit

## Rationale
- Simple WHERE clause filtering is sufficient at our scale
- NULL owner_id = legacy/shared documents (backward compatible)
- Institution sharing via institution_id when needed
- Application-level = easy to test, easy to understand

## Consequences
- Migration 003_auth adds `owner_id`, `institution_id` columns, indexes
- Upload endpoint sets `owner_id` from JWT user
- List/status/query/delete endpoints filter by owner
- Session memory keyed by session_id (already per-user via frontend)
- Future: RLS can be added as defense-in-depth layer
