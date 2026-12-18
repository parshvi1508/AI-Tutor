from __future__ import annotations

import re
from typing import TYPE_CHECKING, cast

from src.models.query import Citation, GroundingResult

if TYPE_CHECKING:
    from src.retrieval.searcher import RetrievalResult

_PAGE_REF_PATTERN = re.compile(r"\[Page\s+(\d+)\]")

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"you\s+are\s+now", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?prior", re.IGNORECASE),
    re.compile(r"forget\s+(everything|all)", re.IGNORECASE),
]


def extract_citations(response: str, chunks: list[RetrievalResult]) -> list[Citation]:
    all_pages: set[int] = set()
    for chunk in chunks:
        all_pages.update(chunk.source_pages)

    citations: list[Citation] = []
    seen_pages: set[int] = set()

    for match in _PAGE_REF_PATTERN.finditer(response):
        page_num = int(match.group(1))
        if page_num in seen_pages:
            continue
        seen_pages.add(page_num)

        source_chunk = None
        for chunk in chunks:
            if page_num in chunk.source_pages:
                source_chunk = chunk
                break

        if source_chunk:
            citations.append(
                Citation(
                    chunk_id=source_chunk.chunk_id,
                    page_numbers=[page_num],
                    relevant_text=source_chunk.content[:200],
                    confidence=source_chunk.rrf_score,
                )
            )

    return citations


def check_grounding(response: str, chunks: list[RetrievalResult]) -> GroundingResult:
    all_pages: set[int] = set()
    for chunk in chunks:
        all_pages.update(chunk.source_pages)

    valid: list[Citation] = []
    invalid: list[Citation] = []

    for match in _PAGE_REF_PATTERN.finditer(response):
        page_num = int(match.group(1))

        source_chunk = None
        for chunk in chunks:
            if page_num in chunk.source_pages:
                source_chunk = chunk
                break

        citation = Citation(
            chunk_id=source_chunk.chunk_id if source_chunk else chunks[0].chunk_id,
            page_numbers=[page_num],
            relevant_text=source_chunk.content[:200] if source_chunk else "",
            confidence=source_chunk.rrf_score if source_chunk else 0.0,
        )

        if page_num in all_pages:
            valid.append(citation)
        else:
            invalid.append(citation)

    return GroundingResult(
        has_ungrounded_citations=len(invalid) > 0,
        valid_citations=valid,
        invalid_citations=invalid,
    )


def check_prompt_injection(response: str) -> bool:
    return any(p.search(response) for p in _INJECTION_PATTERNS)


def strip_ungrounded_citations(response: str, invalid_pages: set[int]) -> str:
    def _replace(match: re.Match) -> str:
        page_num = int(match.group(1))
        if page_num in invalid_pages:
            return ""
        return cast(str, match.group(0))

    cleaned = _PAGE_REF_PATTERN.sub(_replace, response)
    return re.sub(r"\s{2,}", " ", cleaned).strip()
