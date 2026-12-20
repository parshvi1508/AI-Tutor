from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING
from uuid import UUID

import asyncpg

from src.config import settings
from src.indexing.embedder import Embedder
from src.retrieval.budget import enforce_token_budget
from src.retrieval.query_expansion import (
    generate_hyde_passage,
    is_multi_hop,
    is_vague_query,
    split_subqueries,
)
from src.retrieval.reranker import reciprocal_rank_fusion

if TYPE_CHECKING:
    from openai import AsyncOpenAI

    from src.retrieval.reranker import CrossEncoderReranker

logger = logging.getLogger(__name__)

MAX_QUERY_TOKENS = 200
# The token budget fits about six full-length chunks. Scoring more candidates
# than this mostly adds waiting time: up to 0.4s each on a slow CPU.
RERANK_CANDIDATES = 10


@dataclass
class RetrievalResult:
    chunk_id: UUID
    content: str
    source_pages: list[int]
    parent_heading: str | None
    semantic_score: float
    keyword_score: float
    rrf_score: float
    token_count: int
    cross_encoder_score: float = 0.0
    ocr_confidence: float | None = None
    retrieval_strategy: str = "hybrid"
    chapter: str | None = None
    low_ocr_pages: tuple[int, ...] = ()


def _normalize_query(query: str) -> str:
    return " ".join(query.lower().split())


async def _semantic_search(
    query_embedding: list[float],
    document_id: UUID,
    pool: asyncpg.Pool,
    limit: int = 20,
) -> list[RetrievalResult]:
    rows = await pool.fetch(
        """
        SELECT c.chunk_id, c.content, c.source_pages, c.parent_heading, c.token_count,
               1 - (c.embedding <=> $1::vector) AS semantic_score,
               (SELECT h.content FROM content_blocks h
                WHERE h.document_id=c.document_id AND h.block_type='heading'
                  AND h.content ~* '^(chapter|unit)[[:space:]]+'
                  AND (h.page_number,h.sequence_order) <= (
                     SELECT b.page_number,b.sequence_order FROM content_blocks b
                     WHERE b.block_id=c.source_block_ids[1] AND b.document_id=c.document_id)
                ORDER BY h.page_number DESC,h.sequence_order DESC LIMIT 1) AS chapter,
               ARRAY(SELECT page_number FROM pages WHERE document_id=c.document_id AND page_number=ANY(c.source_pages) AND ocr_confidence < $4 ORDER BY page_number) AS low_ocr_pages,
               (SELECT MIN(p.ocr_confidence)
                FROM pages p
                WHERE p.document_id = c.document_id
                  AND p.page_number = ANY(c.source_pages)) AS min_ocr_confidence
        FROM chunks c
        WHERE c.document_id = $2 AND c.embedding IS NOT NULL
        ORDER BY c.embedding <=> $1::vector
        LIMIT $3
        """,
        str(query_embedding),
        document_id,
        limit,
        settings.LOW_CONFIDENCE_OCR_THRESHOLD,
    )
    return [
        RetrievalResult(
            chunk_id=row["chunk_id"],
            content=row["content"],
            source_pages=row["source_pages"],
            parent_heading=row["parent_heading"],
            semantic_score=float(row["semantic_score"]),
            keyword_score=0.0,
            rrf_score=0.0,
            token_count=row["token_count"],
            chapter=row.get("chapter"),
            low_ocr_pages=tuple(row.get("low_ocr_pages", ())),
            ocr_confidence=float(row["min_ocr_confidence"]) if row["min_ocr_confidence"] is not None else None,
        )
        for row in rows
    ]


async def _keyword_search(
    query: str,
    document_id: UUID,
    pool: asyncpg.Pool,
    limit: int = 20,
) -> list[RetrievalResult]:
    rows = await pool.fetch(
        """
        WITH q AS (
            SELECT websearch_to_tsquery('english', $1) AS tsq
        )
        SELECT c.chunk_id, c.content, c.source_pages, c.parent_heading, c.token_count,
               ts_rank(c.tsvector_content, q.tsq) AS keyword_score,
               (SELECT h.content FROM content_blocks h
                WHERE h.document_id=c.document_id AND h.block_type='heading'
                  AND h.content ~* '^(chapter|unit)[[:space:]]+'
                  AND (h.page_number,h.sequence_order) <= (
                     SELECT b.page_number,b.sequence_order FROM content_blocks b
                     WHERE b.block_id=c.source_block_ids[1] AND b.document_id=c.document_id)
                ORDER BY h.page_number DESC,h.sequence_order DESC LIMIT 1) AS chapter,
               ARRAY(SELECT page_number FROM pages WHERE document_id=c.document_id AND page_number=ANY(c.source_pages) AND ocr_confidence < $4 ORDER BY page_number) AS low_ocr_pages,
               (SELECT MIN(p.ocr_confidence)
                FROM pages p
                WHERE p.document_id = c.document_id
                  AND p.page_number = ANY(c.source_pages)) AS min_ocr_confidence
        FROM chunks c, q
        WHERE c.document_id = $2
          AND c.tsvector_content @@ q.tsq
        ORDER BY keyword_score DESC
        LIMIT $3
        """,
        query,
        document_id,
        limit,
        settings.LOW_CONFIDENCE_OCR_THRESHOLD,
    )
    return [
        RetrievalResult(
            chunk_id=row["chunk_id"],
            content=row["content"],
            source_pages=row["source_pages"],
            parent_heading=row["parent_heading"],
            semantic_score=0.0,
            keyword_score=float(row["keyword_score"]),
            rrf_score=0.0,
            token_count=row["token_count"],
            chapter=row.get("chapter"),
            low_ocr_pages=tuple(row.get("low_ocr_pages", ())),
            ocr_confidence=float(row["min_ocr_confidence"]) if row["min_ocr_confidence"] is not None else None,
        )
        for row in rows
    ]


async def hybrid_search(
    query: str,
    document_id: UUID,
    pool: asyncpg.Pool,
    embedder: Embedder,
    top_k: int = 10,
    token_budget: int = 3000,
    cross_encoder: CrossEncoderReranker | None = None,
    query_embedding_override: list[float] | None = None,
) -> list[RetrievalResult]:
    normalized = _normalize_query(query)

    import tiktoken

    enc = tiktoken.get_encoding("cl100k_base")

    import asyncio

    from src.api.deps import thread_pool

    loop = asyncio.get_running_loop()

    from src.observability.tracing import get_tracer

    tracer = get_tracer()

    query_embedding: list[float] | None = None
    if query_embedding_override is not None:
        query_embedding = query_embedding_override
    else:
        tokens = enc.encode(normalized)
        truncated_for_embed = enc.decode(tokens[:MAX_QUERY_TOKENS])
        try:
            with tracer.start_as_current_span("embedding.encode_query"):
                query_embedding = await loop.run_in_executor(
                    thread_pool,
                    embedder.embed_query_sync,
                    truncated_for_embed,
                )
        except Exception:
            # Embedding model unavailable/erroring: fall back to keyword-only
            # retrieval instead of failing the whole query (spec 4.1: hybrid
            # retrieval should degrade, not hard-fail, when one leg breaks).
            logger.exception("Query embedding failed; falling back to keyword-only search")

    with tracer.start_as_current_span("retrieval.hybrid_search"):
        if query_embedding is not None:
            semantic_results, keyword_results = await asyncio.gather(
                _semantic_search(query_embedding, document_id, pool),
                _keyword_search(normalized, document_id, pool),
            )
        else:
            semantic_results = []
            keyword_results = await _keyword_search(normalized, document_id, pool)

        fused = reciprocal_rank_fusion(semantic_results, keyword_results)

        if cross_encoder is not None:
            try:
                with tracer.start_as_current_span("retrieval.cross_encoder_rerank"):
                    top_candidates = fused[: max(RERANK_CANDIDATES, top_k)]
                    fused = await loop.run_in_executor(
                        thread_pool,
                        cross_encoder.rerank_sync,
                        query,
                        top_candidates,
                        top_k,
                    )
            except Exception:
                logger.exception("Cross-encoder reranking failed; falling back to RRF-fused order")
                fused = fused[:top_k]
        else:
            fused = fused[:top_k]

    fused = enforce_token_budget(fused, token_budget)

    return fused


def _result_score(r: RetrievalResult) -> float:
    return r.cross_encoder_score or r.rrf_score


async def retrieve_for_query(
    query: str,
    document_id: UUID,
    pool: asyncpg.Pool,
    embedder: Embedder,
    llm_client: AsyncOpenAI | None = None,
    top_k: int = 10,
    cross_encoder: CrossEncoderReranker | None = None,
) -> list[RetrievalResult]:
    """Retrieval entrypoint that adds HyDE query expansion and multi-hop splitting
    on top of plain hybrid_search, per spec sections 4.2 and 4.3."""
    import asyncio

    strategy = "hybrid"

    if llm_client is not None and is_multi_hop(query):
        subqueries = await split_subqueries(query, llm_client)
        if len(subqueries) > 1:
            strategy = "multi_hop"
            results_per_sub = await asyncio.gather(
                *(
                    hybrid_search(
                        sq,
                        document_id,
                        pool,
                        embedder,
                        top_k,
                        settings.MULTI_HOP_TOKEN_BUDGET,
                        cross_encoder,
                    )
                    for sq in subqueries
                )
            )
            merged: dict[str, RetrievalResult] = {}
            for results in results_per_sub:
                for r in results:
                    key = str(r.chunk_id)
                    existing = merged.get(key)
                    if existing is None or _result_score(r) > _result_score(existing):
                        merged[key] = r
            deduped = sorted(merged.values(), key=lambda r: -_result_score(r))
            results = enforce_token_budget(deduped, settings.MULTI_HOP_TOKEN_BUDGET)
            for r in results:
                r.retrieval_strategy = strategy
            return results

    if llm_client is not None and settings.HYDE_ENABLED and is_vague_query(query):
        hyde_passage = await generate_hyde_passage(query, llm_client)
        if hyde_passage:
            from src.api.deps import thread_pool

            strategy = "hyde"
            loop = asyncio.get_running_loop()
            try:
                hyde_embedding = await loop.run_in_executor(thread_pool, embedder.embed_query_sync, hyde_passage)
            except Exception:
                logger.exception("HyDE embedding failed; falling back to plain hybrid search")
                strategy = "hybrid"
            else:
                results = await hybrid_search(
                    query,
                    document_id,
                    pool,
                    embedder,
                    top_k,
                    cross_encoder=cross_encoder,
                    query_embedding_override=hyde_embedding,
                )
                for r in results:
                    r.retrieval_strategy = strategy
                return results

    results = await hybrid_search(query, document_id, pool, embedder, top_k, cross_encoder=cross_encoder)
    for r in results:
        r.retrieval_strategy = strategy
    return results
