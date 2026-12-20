# ELYRA: AI Textbook Tutor

Upload a textbook PDF or scan, ask questions by typing or speaking, and get answers grounded in the actual pages with citations.

**Live:** [elyra-frontend.vercel.app](https://elyra-frontend.vercel.app)

## What it does

1. **Upload** PDF, JPG, JPEG, PNG, TIFF or TIF files (100 MB and 500 pages by default). A multipage TIFF becomes one navigable PDF.
2. **OCR + structuring** extracts text, headings, tables and equations, preserving page provenance.
3. **Chunking + embedding** indexes content for hybrid retrieval (semantic + keyword + cross-encoder reranking).
4. **Ask anything**: type or speak. Answers cite the textbook pages they drew from, with a link to view the corresponding PDF page.
5. **Voice I/O**: Whisper STT via Groq API, Kokoro TTS with browser-voice fallback.
6. **Study modes**: Answer, Quiz, Summary and Step-by-Step share the SSE route. Quiz choices appear after validation so the draft does not reveal the key.
7. **Inspect Answer** shows the passages supplied to generation, ranking scores, page warnings and claim checks. The saved conversation includes this snapshot in the browser. Signing out clears local conversations.

## Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, asyncpg, Redis |
| Database | PostgreSQL 16, pgvector (HNSW) |
| OCR | Surya (separate microservice) |
| Embeddings | intfloat/e5-base-v2 (separate microservice) |
| LLM | Groq API (Llama 3.3 70B), OpenAI-compatible |
| STT | Groq Whisper API (whisper-large-v3) |
| TTS | kokoro-onnx, browser SpeechSynthesis fallback |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, React Router |
| Hosting | Render (API + OCR + embedding services), Vercel (frontend) |

## Quick start

### Backend

```bash
cp .env.example .env   # fill in DATABASE_URL, REDIS_URL, LLM_API_KEY, JWT_SECRET, GROQ_WHISPER_API_KEY
pip install -r requirements.txt
uvicorn src.api.routes:app --reload
```

### Frontend

```bash
cd frontend-react
cp .env.example .env.development.local   # set VITE_API_URL
npm install
npm run dev
```

### Docker

```bash
docker compose up --build
```

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Yes | PostgreSQL connection string (Neon recommended) |
| `REDIS_URL` | Yes | Redis/Upstash connection string |
| `LLM_API_KEY` | Yes | Groq API key for LLM inference |
| `JWT_SECRET` | Yes | Random string, min 32 characters |
| `GROQ_WHISPER_API_KEY` | No | Separate Groq key for Whisper STT (avoids rate-limit conflicts with LLM) |
| `OCR_SERVICE_URL` | No | URL of the OCR microservice (empty = local OCR) |
| `EMBEDDING_SERVICE_URL` | No | URL of the embedding microservice (empty = local embeddings) |
| `CORS_ORIGINS` | No | Comma-separated origins, default `*` |

## Architecture

```
┌─────────────┐    ┌──────────────┐    ┌───────────────────┐
│   Frontend   │───▶│   FastAPI    │───▶│  PostgreSQL +     │
│  (Vercel)    │    │  (Render)    │    │  pgvector (Neon)  │
└─────────────┘    └──────┬───────┘    └───────────────────┘
                          │
              ┌───────────┼───────────┐
              ▼           ▼           ▼
        ┌──────────┐ ┌─────────┐ ┌─────────┐
        │ OCR svc  │ │Embedding│ │  Redis   │
        │ (Render) │ │  svc    │ │(Upstash) │
        └──────────┘ └─────────┘ └─────────┘
```

Three services run on Render free tier. OCR and embedding are split out to stay within 512 MB RAM per service.

## Project layout

```
src/
  api/          FastAPI routes + middleware
  auth/         JWT authentication
  config.py     All settings from env vars
  db.py         asyncpg pool, migrations, job queue
  models/       Pydantic v2 schemas
  ocr/          PDF processing, OCR pipeline
  indexing/     Chunking, embedding, vector storage
  retrieval/    Hybrid search, cross-encoder reranking
  tutor/        LLM prompting, grounding, citations, streaming
  voice/        STT (Groq Whisper), TTS (Kokoro)
  eval/         Evaluation runner

frontend-react/
  src/pages/        One file per route
  src/features/     Chat, voice, library modules
  src/components/   Reusable UI components
  src/lib/          API client, auth, preferences

ocr_service/        Standalone OCR microservice (Surya)
embedding_service/  Standalone embedding + reranking microservice
specs/              Module specifications
decisions-tradeoffs/  Architecture Decision Records
```

## API endpoints

| Method | Path | Description |
|---|---|---|
| POST | `/v1/auth/register` | Create account |
| POST | `/v1/auth/login` | Sign in |
| POST | `/v1/documents/upload` | Upload a PDF or scan |
| GET | `/v1/documents/{id}/status` | Processing status |
| POST | `/v1/query` | Ask a question (JSON response) |
| POST | `/v1/query/stream` | Ask a question (SSE stream) |
| POST | `/v1/voice/transcribe` | Speech to text |
| POST | `/v1/voice/synthesize` | Text to speech |
| GET | `/v1/health` | Liveness check |

## Key engineering decisions

The assessment brief asks seven questions directly. Full reasoning and alternatives considered are in `decisions-tradeoffs/` (27 ADRs) and `documentation.md`; short answers here.

| Question | Answer |
|---|---|
| OCR engine, language/table/math support | PyMuPDF for searchable PDFs, Surya as OCR fallback for scans, chosen per page (ADR-001). Table and equation structure enriched separately (`src/ocr/tables.py`, `equations.py`). Validated on English Latin-script textbooks; non-Latin-script OCR accuracy is unverified. |
| LLM, where it runs, context window, data handling | Groq-hosted Llama 3.3 70B via an OpenAI-compatible client, swappable by env var (ADR-002). Context is kept within budget by an explicit token-budget step (`src/retrieval/budget.py`) before every call, not by relying on the provider's max window. No prompt/response content is persisted beyond the 2-hour Redis session TTL and PII-scrubbed logs. |
| Whisper: local or hosted, model size, language, hardware, latency | Both: Groq-hosted `whisper-large-v3` when `GROQ_WHISPER_API_KEY` is set (no local hardware, low latency), else local `faster-whisper` "base" on CPU int8 (`src/voice/stt.py`). Multilingual accuracy not benchmarked. |
| Kokoro package/version, voices, languages, licence, runtime | `kokoro-onnx`, CPU-only ONNX runtime. **Currently unpinned** in `requirements.txt` / `tts_service/requirements.txt`, a real gap to fix before any production deployment. |
| Vector database and embedding model | pgvector (HNSW) inside the same Postgres instance as documents/metadata, one database for everything (ADR-003, ADR-007). Embeddings: `intfloat/e5-base-v2`, 768d (ADR-017, superseded by ADR-020). |
| Target languages, age groups, textbook formats, concurrent users | Not formally specified anywhere in code or ADRs. Working assumption as built: English, secondary/undergraduate level (beginner/intermediate/advanced selector, no age gate), PDF/scanned-PDF/JPG/PNG/TIFF input, single-student assessment scale (free-tier infra, not sized for a classroom rollout). |
| Data retention, copyright, consent, institutional approval | Not a written policy. What exists: terms-of-use acceptance timestamp, manual document/account deletion. Missing: a time-based retention schedule for PDFs/transcripts/audio, a consent workflow beyond account terms, and any institutional-approval process. |

## Known gaps

Honest list, so a reviewer finds these named here first, not discovered:

- **Chat history is session memory, not a durable transcript.** Server-side it lives in Redis (`src/tutor/session.py`, last 10 exchanges, 2-hour TTL) to keep follow-ups coherent. Client-side the frontend mirrors it in `localStorage` (capped 60 messages, cleared on sign-out). There is no Postgres table for conversation history and no endpoint to list past conversations.
- **No WebSocket transport.** Real-time answer streaming uses Server-Sent Events instead (`POST /v1/query/stream`, consumed in `frontend-react/src/lib/sse.ts`), a deliberate choice for a one-directional stream, but a literal "websockets" check will read as missing even though token-by-token streaming is fully implemented.
- **No malware scanning on uploads**, only file-signature (magic-byte) type validation.
- **No automatic retention/deletion schedule** for stored PDFs or generated audio beyond the 2-hour session TTL.
- **`kokoro-onnx` is unpinned** in both requirements files.
- **OCR's core modules have no structured logging** (`src/ocr/pipeline.py`, `layout.py`, `structurer.py`, `validator.py`, plus `indexing/chunker.py` and `tutor/prompt.py`), unlike retrieval, grounding and voice, which are.

See `documentation.md` for the full section-by-section mapping against the technical documentation brief, including what exceeds it (claim-level grounding verification, conversation-aware and adaptive retrieval, quiz/summary/step-by-step tutor modes).

