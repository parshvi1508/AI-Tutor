# ADR-022: Torch-free inference service and isolated voice models

## Status
Accepted. Verified locally in containers capped at 512MB and 1 CPU; not yet
deployed to Render.

## Context
The API ran out of memory on a 512MB Render instance. Moving embeddings to
their own service had not fixed it, because the API still imported torch for
the cross-encoder, and Whisper and Kokoro loaded into the same process.

Other faults surfaced while testing the whole flow:

- `llama-3.3-70b-versatile` now returns 404 from Groq.
- The configured Kokoro repository returns 401, so speech never worked.
- The uploaded PDF was deleted as soon as processing finished, so a citation
  could never open its page (this broke ADR-014).
- The tokenizer vocabulary was downloaded during the first question after every
  restart.

## Decision
1. **ONNX instead of torch.** Embeddings (e5-base-v2) and the reranker (MiniLM)
   run as int8 models on ONNX Runtime. The embedding service serves both, and
   the API calls it when `EMBEDDING_SERVICE_URL` is set. Without that variable
   the same code runs in-process, which keeps local setup simple.
2. **One text per inference.** Textbook chunks usually fill the 512-token
   limit, and a batch of four exceeded 512MB. Batching is not faster on one
   thread. The reranker scores 10 candidates instead of 20, because each can
   take 0.4s and the token budget fits about six chunks.
3. **Voice in a child process**, one model at a time, stopped after 60 idle
   seconds. If memory does run out, the kernel kills that child and not the API.
4. **`openai/gpt-oss-120b`** is the default LLM. Helper calls (rewriting, HyDE,
   sub-questions) use low reasoning effort, because they delay the first word.
5. **Kokoro int8** files come from the kokoro-onnx GitHub release and are baked
   into the image, together with Whisper and the tokenizer vocabulary.
6. **Speech stops when nobody is listening.** The server checks between
   segments whether the client has disconnected.

## Measurements
| What | Result |
|---|---|
| API peak memory, dense 40-page textbook | 229MB |
| Embedding service peak memory, same textbook | 382MB |
| Embedding service peak memory, worst case tested | 399MB |
| Upload to ready, dense 40-page textbook | 92s |
| Question to first word, same textbook | 4.0s |
| int8 vs stored float vectors, mean cosine similarity | 0.990 |
| Top-10 retrieval overlap, int8 vs float | 0.91 |
| Query rewrite, default vs low reasoning effort | 3.5s, 0.4s |
| Follow-up question to first word, 3-page sample, before and after | 14.4s, 1.6s |

Timings are from a laptop CPU without VNNI instructions, limited to one core.
Render will differ.

Existing vectors stay valid, so textbooks do not need re-indexing.

## Consequences
- **Positive**: No torch in the API or embedding images. A voice failure cannot
  take down text learning.
- **Negative**: Whisper `base` was killed on a 26-second recording at 512MB, so
  Render uses `tiny`, which is less accurate. Students can correct the
  transcript before sending it.
- **Negative**: Kokoro is slower than real time on one CPU (about 8s for 5s of
  audio when warm). The web client plays it in parts and switches to the
  device's own voice when the server falls behind. A faster CPU removes this.
- **Negative**: Switching between listening and speaking reloads a model.
- **Risk**: Groq's free tier allows a limited number of requests per day, and a
  follow-up question can use up to three.
- **Not verified**: the OCR image was not built or run here, so scanned PDFs
  remain untested after its dependency changes.
