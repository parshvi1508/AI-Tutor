import logging
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

import asyncpg

from src.indexing.embedder import Embedder
from src.retrieval.budget import enforce_token_budget
from src.retrieval.reranker import reciprocal_rank_fusion

logger = logging.getLogger(__name__)

MAX_QUERY_TOKENS = 200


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


class CrossEncoder(Protocol):
    def rerank_sync(
        self,
        query: str,
        results: list[RetrievalResult],
        top_k: int = 10,
    ) -> list[RetrievalResult]: ...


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
        SELECT chunk_id, content, source_pages, parent_heading, token_count,
               1 - (embedding <=> $1::vector) AS semantic_score
        FROM chunks
        WHERE document_id = $2
        ORDER BY embedding <=> $1::vector
        LIMIT $3
        """,
        str(query_embedding),
        document_id,
        limit,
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
        SELECT chunk_id, content, source_pages, parent_heading, token_count,
               ts_rank(tsvector_content, plainto_tsquery('english', $1)) AS keyword_score
        FROM chunks
        WHERE document_id = $2
          AND tsvector_content @@ plainto_tsquery('english', $1)
        ORDER BY keyword_score DESC
        LIMIT $3
        """,
        query,
        document_id,
        limit,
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
    cross_encoder: CrossEncoder | None = None,
) -> list[RetrievalResult]:
    normalized = _normalize_query(query)

    import tiktoken

    enc = tiktoken.get_encoding("cl100k_base")
    tokens = enc.encode(normalized)
    truncated_for_embed = enc.decode(tokens[:MAX_QUERY_TOKENS])

    import asyncio

    from src.api.deps import thread_pool

    loop = asyncio.get_running_loop()
    query_embedding = await loop.run_in_executor(
        thread_pool,
        embedder.embed_query_sync,
        truncated_for_embed,
    )

    semantic_results, keyword_results = await asyncio.gather(
        _semantic_search(query_embedding, document_id, pool),
        _keyword_search(normalized, document_id, pool),
    )

    fused = reciprocal_rank_fusion(semantic_results, keyword_results)

    if cross_encoder is not None:
        top_candidates = fused[:20]
        fused = await loop.run_in_executor(
            thread_pool,
            cross_encoder.rerank_sync,
            query,
            top_candidates,
            top_k,
        )
    else:
        fused = fused[:top_k]

    fused = enforce_token_budget(fused, token_budget)

    return fused
