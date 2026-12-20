from __future__ import annotations

import re
from typing import TYPE_CHECKING

from src.models.query import Citation, GroundingResult

if TYPE_CHECKING:
    from src.retrieval.searcher import RetrievalResult

_PAGE_REF_PATTERN = re.compile(r"\[Page\s+(\d+)\]")

# Models drift from the requested [Page X]: "[Pages 1, 2]", "【Page 3】", "[p. 4-6]".
_LOOSE_PAGE_REF = re.compile(r"[\[【]\s*(?:pages?|pp?\.)\s*(\d[\d\s,\u2013-]*)[^\]】]{0,40}[\]】]", re.IGNORECASE)
_MAX_RANGE = 20

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(
        r"(?:^|[\n.!?])\s*you\s+are\s+now\s+(?:a|an|my|the|in)\s+(?!ready|able|prepared|equipped)", re.IGNORECASE
    ),
    re.compile(r"disregard\s+(all\s+)?prior", re.IGNORECASE),
    re.compile(r"forget\s+(everything|all)", re.IGNORECASE),
]


def _expand_pages(spec: str) -> list[int]:
    pages: list[int] = []
    for part in spec.split(","):
        numbers = [int(n) for n in re.findall(r"\d+", part)]
        if len(numbers) == 2 and 0 < numbers[1] - numbers[0] <= _MAX_RANGE:
            pages.extend(range(numbers[0], numbers[1] + 1))
        else:
            pages.extend(numbers)
    return pages


def normalize_page_references(response: str) -> str:
    """Rewrites page references to the canonical [Page X] form, so citations
    are validated and shown whichever style the model used."""
    return _LOOSE_PAGE_REF.sub(lambda m: " ".join(f"[Page {p}]" for p in _expand_pages(m.group(1))), response)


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


def _claim_around_citation(response: str, start: int) -> str:
    """The sentence or clause surrounding a [Page N] marker, without the
    citation markers themselves (they would inflate the word count)."""
    left = response.rfind(".", 0, start)
    right = response.find(".", start)
    raw = response[left + 1 : right + 1 if right >= 0 else len(response)]
    return _PAGE_REF_PATTERN.sub("", raw).strip()


_STOPWORDS = {"the", "and", "for", "are", "was", "were", "been", "also", "that", "this", "with", "from", "have", "has"}


def _content_overlap(claim: str, chunk_text: str) -> float:
    """What fraction of the claim's informative words appear in the chunk."""
    claim_words = set(re.findall(r"\w{3,}", claim.lower())) - _STOPWORDS
    if len(claim_words) < 3:
        return 1.0
    chunk_words = set(re.findall(r"\w{3,}", chunk_text.lower()))
    return len(claim_words & chunk_words) / len(claim_words)


_MIN_OVERLAP = 0.25


def check_grounding(response: str, chunks: list[RetrievalResult]) -> GroundingResult:
    from src.models.query import ClaimVerification

    all_pages: set[int] = set()
    for chunk in chunks:
        all_pages.update(chunk.source_pages)

    valid: list[Citation] = []
    invalid: list[Citation] = []
    claim_verifications: list[ClaimVerification] = []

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

        claim = _claim_around_citation(response, match.start())

        if page_num not in all_pages or source_chunk is None:
            invalid.append(citation)
            claim_verifications.append(
                ClaimVerification(
                    claim=claim,
                    status="insufficient",
                    page_numbers=[page_num],
                    confidence=0.0,
                )
            )
        else:
            overlap = _content_overlap(claim, source_chunk.content)
            if overlap >= _MIN_OVERLAP:
                valid.append(citation)
                claim_verifications.append(
                    ClaimVerification(
                        claim=claim,
                        status="supported",
                        evidence_text=source_chunk.content[:300],
                        page_numbers=[page_num],
                        confidence=overlap,
                    )
                )
            else:
                invalid.append(citation)
                claim_verifications.append(
                    ClaimVerification(
                        claim=claim,
                        status="contradictory" if overlap < 0.1 else "insufficient",
                        evidence_text=source_chunk.content[:300] if source_chunk else "",
                        page_numbers=[page_num],
                        confidence=overlap,
                    )
                )

    return GroundingResult(
        has_ungrounded_citations=len(invalid) > 0,
        valid_citations=valid,
        invalid_citations=invalid,
        claim_verifications=claim_verifications,
    )


def check_prompt_injection(response: str) -> bool:
    return any(p.search(response) for p in _INJECTION_PATTERNS)


def strip_ungrounded_citations(response: str, invalid_pages: set[int]) -> str:
    def _replace(match: re.Match[str]) -> str:
        page_num = int(match.group(1))
        if page_num in invalid_pages:
            return ""
        return match.group(0)

    cleaned = _PAGE_REF_PATTERN.sub(_replace, response)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()
