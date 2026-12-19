"""Equation LaTeX extraction for EQUATION content blocks (spec 5.3).

pix2tex is a large, optional torch-based dependency. When it is not installed
this degrades to the existing heuristic text (never fabricates LaTeX). Stores
both the original OCR/text-layer content and the extracted LaTeX side by side
so the raw OCR output stays preserved per AI_TUTOR_CONSTRAINTS #1.
"""

from __future__ import annotations

import logging
from pathlib import Path

from src.models.document import BlockType, BoundingBox, Page

logger = logging.getLogger(__name__)

_model = None
_pix2tex_available: bool | None = None


def _get_model():
    global _model, _pix2tex_available
    if _pix2tex_available is False:
        return None
    if _model is not None:
        return _model
    try:
        from pix2tex.cli import LatexOCR

        _model = LatexOCR()
        _pix2tex_available = True
        return _model
    except ImportError:
        logger.info("pix2tex not installed, skipping LaTeX equation extraction")
        _pix2tex_available = False
        return None
    except Exception:
        logger.warning("Failed to load pix2tex model, skipping LaTeX equation extraction", exc_info=True)
        _pix2tex_available = False
        return None


def _find_matching_bbox(content: str, bboxes: list[BoundingBox]) -> BoundingBox | None:
    for bb in bboxes:
        if bb.text.strip() and content.startswith(bb.text.strip()):
            return bb
    return None


def extract_latex_for_bbox_sync(file_path: Path, page_num: int, bbox: BoundingBox) -> str | None:
    model = _get_model()
    if model is None:
        return None

    try:
        import fitz
        from PIL import Image

        doc = fitz.open(str(file_path))
        try:
            page = doc[page_num - 1]
            padding = 4.0
            clip = fitz.Rect(
                max(bbox.x - padding, 0),
                max(bbox.y - padding, 0),
                bbox.x + bbox.w + padding,
                bbox.y + bbox.h + padding,
            )
            pix = page.get_pixmap(dpi=300, clip=clip)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        finally:
            doc.close()

        latex = model(img)
        return latex.strip() or None
    except Exception:
        logger.warning("LaTeX extraction failed for page %d", page_num, exc_info=True)
        return None


def enrich_equations_sync(pages: list[Page], file_path: Path) -> list[Page]:
    """Best-effort: attach extracted LaTeX to EQUATION blocks in place."""
    if _get_model() is None:
        return pages

    for page in pages:
        for i, block in enumerate(page.content_blocks):
            if block.block_type != BlockType.EQUATION:
                continue
            bbox = _find_matching_bbox(block.content, page.bounding_boxes)
            if bbox is None:
                continue
            latex = extract_latex_for_bbox_sync(file_path, page.page_number, bbox)
            if latex:
                page.content_blocks[i] = block.model_copy(
                    update={"content": f"{block.content}\n[LaTeX: {latex}]"}
                )
    return pages
