"""Shared OCR pipeline steps that run identically whether the caller is the
main app's local (non-split) path or the standalone ocr_service."""

import re
from pathlib import Path

from src.models.document import BlockType, Page

MIN_TABLE_AGREEMENT = 0.8


def _matching_table(content: str, candidates: list[str]) -> str | None:
    """The extracted table holding the same words as a detected one. Matching
    by position instead could overwrite a table with a different one, or with
    the whole page, which camelot sometimes reads as a single table."""
    words = set(re.findall(r"\w+", content))

    def agreement(candidate: str) -> float:
        other = set(re.findall(r"\w+", candidate))
        return len(words & other) / max(len(words | other), 1)

    best = max(candidates, key=agreement, default=None)
    return best if best is not None and agreement(best) >= MIN_TABLE_AGREEMENT else None


def enrich_tables_and_equations(pages: list[Page], file_path: Path) -> list[Page]:
    """Best-effort structured table extraction (camelot) and equation LaTeX
    extraction (pix2tex), run in a thread pool since both do blocking I/O/CPU
    work. Runs in-process rather than a subprocess pool so it can reuse the
    lazily-loaded pix2tex model across pages within a document."""
    from src.ocr.equations import enrich_equations_sync
    from src.ocr.tables import extract_tables_sync

    pages = enrich_equations_sync(pages, file_path)

    for page in pages:
        if not any(b.block_type == BlockType.TABLE for b in page.content_blocks):
            continue
        candidates = extract_tables_sync(file_path, page.page_number)
        for i, block in enumerate(page.content_blocks):
            table = _matching_table(block.content, candidates) if block.block_type == BlockType.TABLE else None
            if table:
                page.content_blocks[i] = block.model_copy(update={"content": table})

    return pages
