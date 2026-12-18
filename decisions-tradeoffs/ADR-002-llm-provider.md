# ADR-002: LLM Provider Selection

## Status
Accepted

## Context
Need an LLM for tutoring responses. Must be free. Must be swappable so evaluators can plug in their own provider.

## Decision
Groq (Llama 3.3 70B) as default provider. All LLM calls go through OpenAI-compatible interface (`AsyncOpenAI` client). Provider swappable by changing `LLM_BASE_URL` and `LLM_API_KEY` env vars.

## Alternatives Considered
- **Together.ai free tier**: Similar to Groq but less reliable uptime. Higher rate limits (60 req/min) but slower inference.
- **Local Ollama**: No network dependency, but 70B models don't run on most CPUs. 7B models have significantly lower quality.
- **OpenAI GPT-4o-mini**: Best output quality, but costs money. Assessment requires free compute.

## Consequences
- **Positive**: Fastest free inference. Good quality. OpenAI-compatible API means zero code changes to swap providers. Evaluators can test with GPT-4o by setting two env vars.
- **Negative**: Rate limited to 30 req/min on free tier. Groq may change free tier terms. Network dependency.
- **Risk**: Groq free tier disappears or changes limits.
- **Mitigation**: OpenAI-compatible interface means any provider works. Document how to swap in README. Rate limiter set to match Groq limits, adjustable via env var.
