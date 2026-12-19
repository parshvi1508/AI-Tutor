"""Shared OCR pipeline steps that run identically whether the caller is the
main app's local (non-split) path or the standalone ocr_service."""

from pathlib import Path

from src.models.document import BlockType, Page


def enrich_tables_and_equations(pages: list[Page], file_path: Path) -> list[Page]:
    """Best-effort structured table extraction (camelot) and equation LaTeX
    extraction (pix2tex), run in a thread pool since both do blocking I/O/CPU
    work. Runs in-process rather than a subprocess pool so it can reuse the
    lazily-loaded pix2tex model across pages within a document."""
    from src.ocr.equations import enrich_equations_sync
    from src.ocr.tables import extract_tables_sync

    pages = enrich_equations_sync(pages, file_path)

    for page in pages:
        table_blocks = [b for b in page.content_blocks if b.block_type == BlockType.TABLE]
        if not table_blocks:
            continue
        markdown_tables = extract_tables_sync(file_path, page.page_number)
        for block, markdown in zip(table_blocks, markdown_tables, strict=False):
            idx = page.content_blocks.index(block)
            page.content_blocks[idx] = block.model_copy(update={"content": markdown})

    return pages
