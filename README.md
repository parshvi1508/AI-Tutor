# ELYRA — AI Textbook Tutor

Upload a textbook PDF or scan, ask questions by typing or speaking, and get answers grounded in the actual pages with citations.

**Live:** [elyra-frontend.vercel.app](https://elyra-frontend.vercel.app)

## What it does

1. **Upload** PDF, JPG, JPEG, PNG, TIFF or TIF files (100 MB and 500 pages by default). A multipage TIFF becomes one navigable PDF.
2. **OCR + structuring** extracts text, headings, tables and equations, preserving page provenance.
3. **Chunking + embedding** indexes content for hybrid retrieval (semantic + keyword + cross-encoder reranking).
4. **Ask anything** — type or speak. Answers cite the textbook pages they drew from, with a link to view the corresponding PDF page.
5. **Voice I/O** — Whisper STT via Groq API, Kokoro TTS with browser-voice fallback.
6. **Study modes** — Answer, Quiz, Summary and Step-by-Step share the SSE route. Quiz choices appear after validation so the draft does not reveal the key.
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

## License

Proprietary. Built for DeepNova AI Labs.
