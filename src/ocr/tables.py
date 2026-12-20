"""Structured table extraction from text-layer PDFs (spec 5.2).

camelot needs a real PDF page (vector text + line/whitespace layout), so this
only applies to pages extracted via PyMuPDF's text layer. Scanned pages keep
the table layout.py reads from box positions: fabricating table structure
from OCR text without a reliable grid signal would violate the "never invent
missing content" constraint, so no scanned-page fallback is attempted here.
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def rows_to_markdown(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    cells = [[" ".join(str(c).split()).replace("|", "\\|") for c in row] for row in rows]
    cells.insert(1, ["---"] * len(cells[0]))
    return "\n".join(f"| {' | '.join(row)} |" for row in cells)


def extract_tables_sync(file_path: Path, page_num: int) -> list[str]:
    """Return markdown tables found on a single page, or [] if none/unavailable."""
    try:
        import camelot
    except ImportError:
        logger.info("camelot-py not installed, skipping table extraction")
        return []

    try:
        tables = camelot.read_pdf(str(file_path), pages=str(page_num), flavor="lattice")
        if tables.n == 0:
            tables = camelot.read_pdf(str(file_path), pages=str(page_num), flavor="stream")
    except Exception:
        logger.warning("camelot failed on page %d of %s", page_num, file_path, exc_info=True)
        return []

    markdown_tables = []
    for table in tables:
        md = rows_to_markdown(table.df.values.tolist())
        if md:
            markdown_tables.append(md)
    return markdown_tables
