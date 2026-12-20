# ADR-023: Kokoro TTS as standalone authenticated microservice

## Status
Accepted.

## Context
Kokoro ONNX TTS was running in-process inside the main API. On Render
free-tier (512 MB RAM, 0.1 CPU), loading Kokoro alongside the API, Redis
connections, and asyncpg pools caused OOM kills. The OCR and embedding
services had already been split out (ADR-022); TTS was the last heavy model
still in-process.

## Decision
Extract TTS into a standalone FastAPI microservice (`tts_service/`) with its
own Dockerfile and render.yaml entry. The service:

- Bakes Kokoro ONNX models during Docker build (~270 MB layer).
- Exposes `POST /v1/synthesize` with bearer-token auth (`TTS_SERVICE_API_KEY`).
- Uses `BoundedSession` (from `src/voice/kokoro_session.py` pattern) for
  memory-safe ONNX inference.
- Splits input into ≤90-char segments to stay within ONNX memory bounds.
- Returns WAV audio with `X-Audio-Duration` and `X-Sample-Rate` headers.
- Runs behind gunicorn with a single uvicorn worker (free-tier constraint).

The main API's `TextToSpeech` class detects `TTS_SERVICE_URL` in config and
delegates to the remote service via httpx, falling back to local Kokoro when
the env var is unset (local dev).

## Alternatives considered
1. **Keep TTS in-process**: OOM on free tier. Rejected.
2. **External TTS API (ElevenLabs, Google)**: Adds cost and latency. The
   project already has Kokoro ONNX working. Rejected.
3. **Shared inference service for all models**: Over-complex for three models
   with different load patterns. Each service stays independently scalable.

## Consequences
- TTS service adds one more Render free-tier instance.
- Cold starts take ~15s for model load; subsequent requests are fast.
- API never loads Kokoro weights, saving ~200 MB RSS.
- Local development still works without the service (falls back to in-process).
