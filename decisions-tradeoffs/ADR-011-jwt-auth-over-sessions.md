# ADR-011: JWT Authentication Over Server-Side Sessions

**Status:** Accepted  
**Date:** 2026-12-18

## Context
Assessment requires authentication and per-user document isolation. Need auth mechanism that scales horizontally (multiple gunicorn workers, potential multi-instance deployment).

## Decision
JWT-based authentication with HS256 signing. Access tokens (1hr), refresh tokens (7d). Passwords hashed with bcrypt.

## Alternatives Considered
1. **Server-side sessions (Redis-backed)** -- requires session lookup on every request, Redis becomes SPOF for auth
2. **OAuth2 with external provider** -- complex setup, unnecessary for assessment demo
3. **JWT (chosen)** -- stateless, scales horizontally, no session store needed

## Rationale
- Stateless: each worker validates token independently, no shared state
- Simple: `python-jose` for JWT, `passlib[bcrypt]` for passwords
- Frontend stores token in memory (not localStorage -- XSS mitigation)
- Refresh token allows long sessions without exposing long-lived access tokens

## Consequences
- `src/auth/tokens.py` -- create/decode JWT
- `src/auth/dependencies.py` -- `get_current_user()` extracts user from Bearer token
- `src/auth/models.py` -- Pydantic models for register/login/token
- Config: `JWT_SECRET`, `JWT_ALGORITHM`, `JWT_ACCESS_EXPIRE_MINUTES`, `JWT_REFRESH_EXPIRE_DAYS`
- Auth is optional (graceful degradation) -- unauthenticated requests still work but see all documents
- **Security note:** `JWT_SECRET` MUST be changed from default in production
