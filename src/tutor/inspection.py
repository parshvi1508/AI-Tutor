"""Serialize retrieval metadata without issuing fresh searches."""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.config import settings
from src.models.query import Evidence, RetrievalScore

if TYPE_CHECKING:
    from src.retrieval.searcher import RetrievalResult


def scores_for(chunks: list[RetrievalResult]) -> list[RetrievalScore]:
    return [
        RetrievalScore(
            chunk_id=c.chunk_id,
            rrf_score=c.rrf_score,
            semantic_score=c.semantic_score,
            keyword_score=c.keyword_score,
            cross_encoder_score=c.cross_encoder_score,
        )
        for c in chunks
    ]


def evidence_for(chunks: list[RetrievalResult]) -> list[Evidence]:
    return [
        Evidence(
            chunk_id=c.chunk_id,
            content=c.content,
            source_pages=c.source_pages,
            parent_heading=c.parent_heading,
            chapter=c.chapter,
            low_ocr_pages=_affected_pages(c),
        )
        for c in chunks
    ]


def _affected_pages(chunk: RetrievalResult) -> list[int]:
    if chunk.low_ocr_pages:
        return list(chunk.low_ocr_pages)
    if (
        len(chunk.source_pages) == 1
        and chunk.ocr_confidence is not None
        and chunk.ocr_confidence < settings.LOW_CONFIDENCE_OCR_THRESHOLD
    ):
        return chunk.source_pages
    return []


def warnings_for(chunks: list[RetrievalResult]) -> list[str]:
    pages = sorted({p for chunk in chunks for p in _affected_pages(chunk)})
    return [f"Page {p}: low OCR confidence. Check the original scan." for p in pages]
