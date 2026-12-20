# ELYRA (AI Tutor for Students): Technical Documentation

This document maps the system as actually built to the Technical Documentation & System Design brief supplied for the assessment. Section numbers follow the brief. Where the implementation differs from or goes beyond the brief, that is called out explicitly.

## 1. Executive Summary

ELYRA is a voice-enabled learning assistant that teaches students from their own uploaded textbooks. A student uploads a PDF or scan, the system extracts and structures its content, indexes it for hybrid retrieval, and answers questions grounded in the retrieved pages with citations back to the source. Questions can be typed or spoken; answers can be read or played back as speech.

This is a retrieval-augmented generation (RAG) system, matching the brief's architecture: OCR, structured JSON, hybrid retrieval, grounded LLM generation, voice I/O.

## 2. Goals and Scope

Implemented goals from the brief:

- Teach from the student's own uploaded textbook as the primary source.
- Support scanned pages and image-based PDFs via OCR fallback.
- Preserve chapter, section, page and source provenance end to end.
- Structured, schema-versioned JSON as the intermediate representation.
- Typed and voice questions, both routed through the same pipeline.
- Whisper for STT, Kokoro for TTS.
- Explanations, examples, citations, and multiple response modes (answer, quiz, summary, step-by-step), which exceeds the brief's single "teach" mode.
- Grounding disclosure when retrieved evidence is insufficient, including claim-level verification (see section 7).

Out of scope, matching the brief: this does not replace a teacher, does not guarantee OCR accuracy on every handwriting style or degraded scan, does not train a foundation model, and does not reproduce whole textbooks verbatim.

## 3. High-Level Architecture

```mermaid
flowchart TD
    subgraph Offline["Offline: Textbook Ingestion"]
        A[Upload PDF / scan / image] --> B[Page render + preprocess]
        B --> C{Text layer present?}
        C -->|Yes| D[PyMuPDF text extraction]
        C -->|No| E[Surya OCR]
        D --> F[Structure detection: chapters, sections, tables, equations]
        E --> F
        F --> G[JSON validation vs versioned schema]
        G --> H[Chunking]
        H --> I[Embedding + keyword index]
        I --> J[(Postgres + pgvector: JSON, vectors, tsvector)]
    end

    subgraph Online["Online: Student Tutoring"]
        K[Typed question] --> N[Query pipeline]
        L[Spoken question] --> M[Whisper STT]
        M --> N
        N --> O[Hybrid retrieval: vector + BM25-style tsvector]
        O --> P[Cross-encoder rerank + token budget]
        P --> Q[Prompt builder]
        Q --> R[LLM: Groq Llama 3.3 70B]
        R --> S[Claim-level grounding check]
        S --> T[SSE stream: answer + citations]
        T --> U[Display in chat UI]
        T --> V[Kokoro TTS]
        V --> W[Audio playback]
    end

    J -.filtered by document_id.-> O
```

### 3.1 Main components (as built)

| Doc component | Implementation |
|---|---|
| Frontend | React 19 + TypeScript + Vite + Tailwind, on Vercel |
| Backend / orchestration | FastAPI (asyncpg), on Render |
| Background workers | asyncio job queue in Postgres (`src/db.py`), no Celery (see ADR-021) |
| OCR engine | PyMuPDF (text-layer PDFs) + Surya (scanned fallback), standalone microservice (`ocr_service/`) |
| Embedding + rerank | `intfloat/e5-base-v2`, standalone microservice (`embedding_service/`) |
| LLM | Groq API, Llama 3.3 70B / `openai/gpt-oss-120b`, OpenAI-compatible client |
| STT | Groq-hosted `whisper-large-v3`, local `faster-whisper` (base, CPU int8) fallback |
| TTS | `kokoro-onnx`, standalone TTS microservice, browser `SpeechSynthesis` fallback |
| Data layer | PostgreSQL 16 + pgvector (HNSW), Redis (Upstash) for sessions/cache |
| Observability | structlog (JSON, PII-scrubbed), OpenTelemetry tracing, Prometheus metrics |

## 4. Textbook Ingestion Pipeline

Implemented in `src/ocr/`: `preprocess.py` (rotation/skew correction), `extractor.py` (text-layer and OCR text extraction), `layout.py` (column and reading-order detection via `group_rows`), `tables.py` and `equations.py` (structured enrichment), `structurer.py` (chapter/section detection), `validator.py` (schema + page-range validation).

Per-page detection decides text-layer vs. OCR per page, not per document, so a textbook with some scanned inserts in an otherwise searchable PDF is handled correctly (ADR-001). OCR confidence is nullable and never fabricated (ADR-008), matching the brief's explicit instruction not to invent confidence scores.

## 5. JSON Data Model

Schema-versioned (`SCHEMA_VERSION` in `src/config.py`). Every document, chapter, section, content block and chunk carries a stable ID and page provenance, validated before indexing. Original OCR output and the cleaned/structured representation are tracked separately so reprocessing and audit are possible.

## 6. Chunking, Embeddings and Retrieval

```mermaid
flowchart LR
    Q[Student question] --> QN[Normalize]
    QN --> QE[Query embedding]
    QN --> HYDE[HyDE / multi-hop expansion]
    QE --> VEC[pgvector HNSW search]
    HYDE --> VEC
    QN --> KW[tsvector keyword search]
    VEC --> RRF[Reciprocal Rank Fusion]
    KW --> RRF
    RRF --> CE[Cross-encoder rerank]
    CE --> BUD[Token budget selection]
    BUD --> LLM[Prompt + LLM]
```

Hybrid retrieval merges pgvector semantic search with Postgres `tsvector` keyword search, fused with Reciprocal Rank Fusion (k=60, ADR-018) and reranked with a cross-encoder. Retrieval also incorporates conversation context (ADR-009) and adapts to OCR confidence of the candidate passages (ADR-025), both beyond the brief's baseline design. Results are filtered by `document_id` (owner-scoped), matching the brief's filtering requirement.

Evaluation harness in `src/eval/` computes Recall@K, MRR and nDCG against a labelled question set, as the brief recommends.

## 7. LLM Tutoring Layer

The tutor (`src/tutor/`) builds a grounded prompt (`prompt.py`), generates a structured response (`responder.py`) with answer, explanation, example, citations and `grounding_status`, and additionally runs **claim-level grounding verification** (`grounding.py`, ADR-026): each factual claim in the answer is checked against the retrieved passages, batched and capped (`GROUNDING_LLM_VERIFY_MAX_CLAIMS = 8`) to bound latency and cost. This is stricter than the brief's response-level `grounding_status` field alone.

Four response modes are supported beyond the brief's single "teach" mode (ADR-027): answer, quiz, summary and step-by-step. Quiz choices are withheld from the client until the student answers, so the draft response never leaks the key.

## 8. Voice Interaction

**STT:** dual-mode. When `GROQ_WHISPER_API_KEY` is set, transcription uses Groq's hosted `whisper-large-v3`. Otherwise it falls back to local `faster-whisper` (base model, CPU int8), so the system works with zero external STT dependency. The transcript is returned to the client before the question is submitted, so it can be corrected, matching the brief's requirement.

**TTS:** `kokoro-onnx` (ONNX runtime, CPU), with a browser `SpeechSynthesis` fallback so TTS failure never blocks the text answer (brief constraint 13, `src/voice/fallback.py`). Playback speed, pause and replay are client-side controls (`frontend-react/src/features/chat/useSpeech.ts`).

```mermaid
sequenceDiagram
    participant S as Student
    participant F as Frontend
    participant B as Backend
    participant W as Whisper (Groq or local)
    participant T as Tutor pipeline
    participant K as Kokoro TTS

    S->>F: Record question
    F->>B: Upload audio
    B->>W: Transcribe
    W-->>B: Transcript
    B-->>F: Transcript (editable)
    S->>F: Confirm / correct transcript
    F->>B: Submit question (SSE)
    B->>T: Retrieve + generate
    T-->>F: Streamed answer + citations
    F->>B: Request TTS (optional)
    B->>K: Synthesize
    K-->>F: Audio
    F-->>S: Play response
```

## 9. API Design

Actual endpoints (`src/api/routes.py`), matching the brief's illustrative contract:

| Method | Path | Purpose |
|---|---|---|
| POST | `/v1/auth/register`, `/v1/auth/login` | Account creation and sign-in |
| POST | `/v1/documents/upload` | Upload PDF or scan |
| GET | `/v1/documents/{id}/status` | Processing status |
| POST | `/v1/query` | Ask a question, full JSON response |
| POST | `/v1/query/stream` | Ask a question, SSE token stream |
| POST | `/v1/voice/transcribe` | Speech to text |
| POST | `/v1/voice/synthesize` | Text to speech |
| GET | `/v1/health` | Liveness |

## 10. Storage and Infrastructure

Render hosts three split services (API, OCR, embedding) to stay within free-tier memory limits per process (ADR-010, ADR-022). Vercel hosts the frontend. Neon provides managed Postgres with pgvector. Upstash provides managed Redis. Structured logs (structlog), traces (OpenTelemetry) and metrics (Prometheus) give independent visibility into each subsystem, per brief section 10 and constraint 14.

**Known gap:** OCR's core modules (`pipeline.py`, `layout.py`, `structurer.py`, `validator.py`), the chunker, and prompt construction do not yet emit structured log events, unlike retrieval, grounding, and voice. This is the one subsystem not independently observable today and is the next logging work to do.

## 11. Security, Privacy and Responsible Use

Implemented: JWT auth (HS256, bcrypt, refuses weak/default secrets at startup), per-owner document isolation (`owner_id` filtering on every query), encryption in transit (TLS via hosting providers), upload type validation by file-signature check, and account/document deletion with cascading cleanup. Terms-of-use acceptance is recorded with a timestamp per user.

**Known gaps, stated plainly rather than implied as done:**
- No malware/antivirus scanning of uploads, only file-signature (magic-byte) type validation. The brief explicitly asks for malware scanning; this project does not yet do it.
- No automatic time-based retention/deletion policy for stored PDFs or generated TTS audio beyond the 2-hour Redis session TTL. Manual deletion works; scheduled retention does not exist yet.
- No written data-retention, copyright, consent or institutional-approval policy document beyond the terms-acceptance checkbox. See section 15 for the direct answers to these questions as currently assumed for this assessment, not as a reviewed legal policy.

## 12. Error Handling and Fallbacks

SSE streaming emits typed error events for rate limiting, timeout, and LLM unavailability (`src/tutor/streamer.py`). TTS failure falls back to browser speech synthesis and never blocks the text answer. STT failure leaves typed input fully usable.

## 13. Testing and Acceptance Criteria

151 test functions across 18 files (`tests/`), including dedicated coverage for conversation history, SSE streaming, claim-level grounding verification (14 tests), voice (12 tests), and a full end-to-end pipeline test. This covers the functional tests the brief lists: upload and extraction, OCR ordering/confidence flags, schema validation, chunk traceability, in-textbook and out-of-textbook question handling, transcript correction, and TTS/text availability independent of voice failures.

## 14–16. Implementation Phases, Key Engineering Decisions, Risks

27 Architecture Decision Records in `decisions-tradeoffs/` document the reasoning behind nearly every major choice, including alternatives considered and consequences. Section 15 below answers the brief's seven "Key Engineering Decisions to Confirm" directly.

### 15. Key Engineering Decisions, answered

**Which OCR engine, and does it support the textbook's languages, tables and mathematical notation?**
PyMuPDF for searchable PDFs, Surya as OCR fallback for scanned pages, chosen per page (ADR-001). Table structure is enriched via `src/ocr/tables.py`, equations via `src/ocr/equations.py`. Surya's out-of-the-box language support is primarily Latin-script languages; non-Latin-script textbooks (for example Devanagari, CJK, Arabic) have not been validated against this pipeline and should be treated as unverified for this assessment, not confirmed working.

**Which LLM, where does it run, and what are its context-window and data-handling constraints?**
Groq-hosted Llama 3.3 70B (falling back to `openai/gpt-oss-120b` where 3.3 70B is unavailable on the provider), accessed through an OpenAI-compatible client so the provider is swappable via two environment variables (ADR-002). Context window is bounded by an explicit token-budget step before every LLM call (`src/retrieval/budget.py`) so retrieved passages are trimmed to fit, rather than relying on the provider's maximum window. Data leaves the application process over Groq's API; no prompt or response content is persisted by this application beyond the 2-hour Redis session TTL and request logs (which scrub PII fields, see `observability/logging.py`).

**Will Whisper run locally or through a hosted service? Model size, language support, hardware and latency?**
Both, selected automatically: Groq-hosted `whisper-large-v3` when `GROQ_WHISPER_API_KEY` is configured (used in the deployed environment, no local hardware requirement, sub-second to a few seconds depending on audio length and Groq load), otherwise local `faster-whisper` "base" model on CPU with int8 quantization (slower, English-biased quality, no external dependency). Multilingual audio is accepted by both paths but has not been benchmarked for accuracy in this assessment.

**Which Kokoro package/model version and voices? Languages, licence, runtime requirements?**
`kokoro-onnx`, the standard Python ONNX wrapper for Kokoro (ADR chosen per the brief's explicit requirement to use Kokoro, no comparison needed). **The package is currently unpinned in `requirements.txt` and `tts_service/requirements.txt`** (listed as `kokoro-onnx` with no version), which is a genuine gap: a production deployment should pin an exact version and confirm its specific voice list, language coverage and licence before go-live, rather than floating on "latest." Runtime requirement is CPU-only ONNX Runtime, no GPU needed.

**Which vector database and embedding model?**
pgvector (HNSW index) inside the same Postgres instance used for documents and metadata, so there is one database, one connection pool, one backup story (ADR-003, ADR-007). Embedding model is `intfloat/e5-base-v2` (768 dimensions), upgraded from an initial `all-MiniLM-L6-v2` (384 dimensions) for retrieval quality (ADR-017, superseded by ADR-020).

**Target languages, student age groups, textbook formats, expected concurrent users?**
Not formally specified anywhere in the codebase, ADRs or specs, and that absence is itself a gap worth naming rather than quietly assuming. As built and tested, the working assumption has been: English-language textbooks, general secondary/undergraduate reading level (the "learning level" selector offers beginner/intermediate/advanced rather than an age gate), PDF/scanned-PDF/JPG/PNG/TIFF input formats, and single-student-at-a-time assessment-scale usage (the free-tier Render/Neon/Upstash stack and the single-process backend are sized for low concurrency, not a multi-classroom rollout). Supporting more languages, defined age bands, or meaningfully higher concurrency would need explicit requirements and corresponding infrastructure sizing, not just code changes.

**Data retention, copyright, consent and institutional approval requirements?**
Also not formally specified as policy. What exists: a terms-of-use acceptance timestamp per user, and manual document/account deletion. What does not exist: a written retention schedule for uploaded PDFs, OCR output, transcripts, or generated audio; an institutional-approval or consent workflow beyond account terms; or a copyright-compliance review process. The system technically limits itself to short excerpts and summaries rather than full-text reproduction (per the brief's scope), but this has not been reviewed against any specific institution's or jurisdiction's requirements. Treat this area as unresolved for any real deployment beyond the assessment.

## 17. End-to-End Example

Matches the brief's walkthrough: upload, OCR, structuring, JSON validation and storage, chunking and indexing, a spoken question ("Can you explain recursion?"), Whisper transcription with review, hybrid retrieval and reranking, grounded LLM generation with citations, streamed display, and optional Kokoro playback. The one deviation from the brief's framing: the "operational metrics without unnecessarily retaining sensitive audio or student data" goal is only partially met today, since there is no automatic retention/deletion schedule yet (see section 11).

## 18. Chat History, Streaming and Real-Time Transport (explicit answers)

Three questions came up directly during review and are answered here precisely because the brief does not ask them explicitly, but a reviewer will:

- **Is chat history maintained?** Yes, in two layers. Server-side, `src/tutor/session.py` keeps the last 10 exchanges per `(user, document, session)` in Redis with a 2-hour TTL, used to keep follow-up questions coherent (query rewriting against prior turns). This is session memory for the tutoring pipeline, not a durable transcript store: nothing survives a Redis restart, eviction, or the 2-hour window. Client-side, the frontend keeps its own copy per document in `localStorage` (`frontend-react/src/features/chat/conversations.ts`), capped at 60 messages, cleared on sign-out. That is why a student sees their history persist across reloads in the same browser, but not across devices, and not if they sign out or clear local storage. **There is currently no Postgres table for conversation history and no "list my past conversations" endpoint.** This is the single most recruiter-visible gap in the "is this production-grade" sense and is called out directly in the Known Gaps list in the README.
- **Is it done via WebSockets?** No. There is no WebSocket endpoint anywhere in the backend or frontend. Real-time delivery of the LLM's answer uses **Server-Sent Events** instead (`POST /v1/query/stream`, `text/event-stream`, consumed via fetch+ReadableStream in `frontend-react/src/lib/sse.ts` since the browser's native `EventSource` cannot send a POST body). SSE is a deliberate, reasonable choice for this use case: the stream is one-directional (server to client), which is exactly what SSE is for, and it avoids the operational overhead of a WebSocket connection pool on a free-tier host. If a checklist specifically expects the literal word "WebSockets," this will read as missing even though the real-time requirement itself, token-by-token streaming, is fully met.
- **Is there real-time streaming?** Yes. `src/tutor/streamer.py` emits typed SSE events (`retrieval_start`, `llm_chunk`, `citation`, `done`, `error`) as the LLM generates, and the frontend's `useChat.ts` applies them incrementally (batched so the UI does not re-render on every token) so the answer visibly builds word by word rather than appearing all at once.

## 19. Conclusion

The ingestion, structuring, retrieval, grounding and voice pipelines described in the brief are implemented, tested, and in most areas (claim-level grounding, conversation-aware and adaptive retrieval, multiple tutor response modes, split-service deployment under free-tier memory limits) exceed the brief's baseline design. The honest gaps are: conversation history is session-scoped rather than a durable transcript, there is no WebSocket transport (by design, SSE covers the real requirement), uploads are not malware-scanned, the Kokoro package version is unpinned, and no written retention/copyright/consent/institutional-approval policy exists. None of these block a working demo; all of them should be named explicitly to a reviewer rather than discovered by them.
