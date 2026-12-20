import logging
import os
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from pathlib import Path
from uuid import UUID

import fitz
import numpy as np

from src.models.document import BoundingBox, OcrEngine, RawPage

logger = logging.getLogger(__name__)

# Read directly from the environment, not src.config.settings: this module is
# also imported standalone by ocr_service/app.py, which has none of the main
# app's DATABASE_URL/REDIS_URL/LLM_API_KEY/JWT_SECRET configured (nor should
# it need to be).
MAX_UPLOAD_SIZE_MB = int(os.environ.get("MAX_UPLOAD_SIZE_MB", "100"))
MAX_FILE_SIZE = MAX_UPLOAD_SIZE_MB * 1024 * 1024
MAX_PAGES = int(os.environ.get("MAX_PDF_PAGES", "500"))
OCR_TIMEOUT_SECONDS = int(os.environ.get("OCR_TIMEOUT_SECONDS", "300"))


def _page_has_text_layer(page: fitz.Page) -> bool:
    text = page.get_text("text").strip()
    return len(text) > 50


def _line_box(line: dict, block: int) -> BoundingBox | None:
    spans = [s for s in line["spans"] if s["text"].strip()]
    if not spans:
        return None
    x0, y0, x1, y1 = line["bbox"]
    return BoundingBox(
        x=x0,
        y=y0,
        w=x1 - x0,
        h=y1 - y0,
        text="".join(s["text"] for s in line["spans"]),
        font_size=max(spans, key=lambda s: len(s["text"]))["size"],
        bold=all(s["flags"] & fitz.TEXT_FONT_BOLD or "bold" in s["font"].lower() for s in spans),
        block=block,
    )


def _extract_pymupdf_page(page: fitz.Page, page_num: int) -> RawPage:
    raw_text = page.get_text("text")
    lines = [
        _line_box(line, number)
        for number, block in enumerate(page.get_text("dict")["blocks"])
        for line in block.get("lines", [])
    ]
    return RawPage(
        page_number=page_num,
        raw_text=raw_text,
        bounding_boxes=[box for box in lines if box],
        ocr_confidence=None,
        ocr_engine=OcrEngine.PYMUPDF_TEXT_LAYER,
    )


_surya_models: dict | None = None


def _get_surya_models() -> dict | None:
    """Loads surya's detection + recognition predictors (the current
    predictor-based API, surya-ocr>=0.14 -- see requirements.txt). Cached as a
    process-global since each predictor loads a model worth several hundred
    MB; see process_pool's single-worker sizing rationale above."""
    global _surya_models
    if _surya_models is not None:
        return _surya_models
    try:
        from surya.detection import DetectionPredictor
        from surya.recognition import RecognitionPredictor

        _surya_models = {
            "det_predictor": DetectionPredictor(),
            "rec_predictor": RecognitionPredictor(),
        }
        return _surya_models
    except ImportError:
        return None


def _extract_surya_page(page: fitz.Page, page_num: int) -> RawPage:
    models = _get_surya_models()
    if models is None:
        logger.warning("Surya not installed, returning empty text for scanned page %d", page_num)
        return RawPage(
            page_number=page_num,
            raw_text="",
            bounding_boxes=[],
            ocr_confidence=0.0,
            ocr_engine=OcrEngine.SURYA,
        )

    pix = page.get_pixmap(dpi=300)
    from PIL import Image

    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

    from src.ocr.preprocess import preprocess_for_ocr

    img_array = preprocess_for_ocr(np.array(img))
    img = Image.fromarray(img_array)

    # Current surya-ocr recognition is multilingual/script-auto-detecting and
    # takes no language list (unlike the older run_ocr(images, langs, ...)
    # functional API this used to call).
    predictions = models["rec_predictor"]([img], det_predictor=models["det_predictor"])
    result = predictions[0]

    bboxes: list[BoundingBox] = []
    text_parts: list[str] = []
    confidences: list[float] = []

    for line in result.text_lines:
        text_parts.append(line.text)
        bbox = line.bbox
        bboxes.append(
            BoundingBox(
                x=bbox[0],
                y=bbox[1],
                w=bbox[2] - bbox[0],
                h=bbox[3] - bbox[1],
                text=line.text,
            )
        )
        confidences.append(line.confidence or 0.0)

    avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

    return RawPage(
        page_number=page_num,
        raw_text="\n".join(text_parts),
        bounding_boxes=bboxes,
        ocr_confidence=avg_confidence,
        ocr_engine=OcrEngine.SURYA,
    )


def _extract_surya_page_with_timeout(page: fitz.Page, page_num: int) -> RawPage:
    """Surya has no built-in cancellation; bound its wall-clock time per page
    from the outside with a throwaway thread so one bad/huge page can't hang
    the whole document forever (spec 4.3/12: flag as low-confidence, keep going)."""
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(_extract_surya_page, page, page_num)
    try:
        return future.result(timeout=OCR_TIMEOUT_SECONDS)
    except FutureTimeoutError:
        logger.error(
            "OCR timed out after %ds on page %d; marking unreadable and continuing",
            OCR_TIMEOUT_SECONDS,
            page_num,
        )
        return RawPage(
            page_number=page_num,
            raw_text="",
            bounding_boxes=[],
            ocr_confidence=0.0,
            ocr_engine=OcrEngine.SURYA,
        )
    finally:
        executor.shutdown(wait=False)


def extract_pdf_sync(file_path: Path, document_id: UUID) -> list[RawPage]:
    file_size = file_path.stat().st_size
    if file_size > MAX_FILE_SIZE:
        raise ValueError(f"File exceeds {MAX_UPLOAD_SIZE_MB}MB limit")

    doc = fitz.open(str(file_path))
    try:
        if doc.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported")

        page_count = len(doc)
        if page_count > MAX_PAGES:
            raise ValueError(f"PDF exceeds {MAX_PAGES} page limit ({page_count} pages)")
        if page_count == 0:
            return []

        logger.info("Extracting %d pages from %s (doc %s)", page_count, file_path.name, document_id)
        raw_pages: list[RawPage] = []

        for i in range(page_count):
            page = doc[i]
            page_num = i + 1

            if _page_has_text_layer(page):
                raw_page = _extract_pymupdf_page(page, page_num)
            else:
                raw_page = _extract_surya_page_with_timeout(page, page_num)

            if len(raw_page.raw_text) > 50_000:
                logger.warning("Page %d exceeds 50k chars, truncating", page_num)
                raw_page = raw_page.model_copy(update={"raw_text": raw_page.raw_text[:50_000]})

            raw_pages.append(raw_page)

        return raw_pages
    finally:
        doc.close()


async def extract_pdf(file_path: Path, document_id: UUID) -> list[RawPage]:
    # Lazy import: only the main app's local (non-split) OCR path needs
    # src.config/src.api.deps, which ocr_service does not have configured.
    from src.api.deps import process_pool
    from src.config import settings

    return await process_pool.run(
        extract_pdf_sync,
        (file_path, document_id),
        timeout=settings.DOCUMENT_PROCESSING_TIMEOUT_SECONDS,
    )
