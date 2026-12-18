from __future__ import annotations

from prometheus_client import Counter, Histogram

QUERY_DURATION = Histogram(
    "tutor_query_duration_seconds",
    "Time spent processing a query",
    buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
)

RETRIEVAL_CHUNKS = Histogram(
    "tutor_retrieval_chunks_found",
    "Number of chunks found per retrieval",
    buckets=[0, 1, 2, 5, 10, 20],
)

LLM_TOKENS = Counter(
    "tutor_llm_tokens_used",
    "Total LLM tokens used",
    ["type"],
)

OCR_PAGES = Counter(
    "tutor_ocr_pages_processed",
    "Total pages processed by OCR",
)

CACHE_HIT = Counter("tutor_cache_hit_total", "Cache hits")
CACHE_MISS = Counter("tutor_cache_miss_total", "Cache misses")
