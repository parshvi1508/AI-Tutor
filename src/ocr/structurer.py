import re
import statistics
import unicodedata
from uuid import UUID, uuid4

from src.models.document import BlockType, BoundingBox, ContentBlock, Page, RawPage


def _nfc_normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _median_bbox_height(bboxes: list[BoundingBox]) -> float:
    heights = [b.h for b in bboxes if b.h > 0]
    if not heights:
        return 0.0
    return statistics.median(heights)


def _is_heading_bbox(bbox: BoundingBox, median_h: float) -> bool:
    if median_h <= 0:
        return False
    return bbox.h > median_h * 1.3


_MATH_PATTERN = re.compile(
    r"[\u2200-\u22FF\u2A00-\u2AFF\u0391-\u03C9]"
    r"|\\(?:frac|sqrt|sum|int|lim|infty|alpha|beta|gamma|delta)\b"
)

_TABLE_COL_THRESHOLD = 3


def _detect_block_type(text: str, bbox: BoundingBox | None, median_h: float) -> BlockType:
    stripped = text.strip()
    if not stripped:
        return BlockType.PARAGRAPH

    if bbox and _is_heading_bbox(bbox, median_h):
        return BlockType.HEADING

    if _MATH_PATTERN.search(stripped):
        return BlockType.EQUATION

    lines = stripped.split("\n")
    if len(lines) >= 2:
        tab_counts = [line.count("\t") for line in lines]
        if all(c >= _TABLE_COL_THRESHOLD - 1 for c in tab_counts):
            return BlockType.TABLE

    if len(lines) >= 2:
        pipe_counts = [line.count("|") for line in lines]
        if all(c >= 2 for c in pipe_counts):
            return BlockType.TABLE

    if all(re.match(r"^\s*[-•*\d]+[.)]\s", line) for line in lines if line.strip()) and len(lines) >= 2:
        return BlockType.LIST

    return BlockType.PARAGRAPH


def _is_table_region(bboxes: list[BoundingBox]) -> bool:
    if len(bboxes) < 4:
        return False
    x_coords = sorted(set(round(b.x, 0) for b in bboxes))
    if len(x_coords) < 3:
        return False
    x_counts: dict[float, int] = {}
    for b in bboxes:
        rx = round(b.x, 0)
        x_counts[rx] = x_counts.get(rx, 0) + 1
    aligned = sum(1 for c in x_counts.values() if c >= 2)
    return aligned >= 3


def _merge_adjacent_bboxes(bboxes: list[BoundingBox]) -> list[str]:
    if not bboxes:
        return []
    groups: list[list[BoundingBox]] = []
    current_group: list[BoundingBox] = [bboxes[0]]

    for bbox in bboxes[1:]:
        prev = current_group[-1]
        vertical_gap = bbox.y - (prev.y + prev.h)
        if vertical_gap < prev.h * 1.5:
            current_group.append(bbox)
        else:
            groups.append(current_group)
            current_group = [bbox]
    groups.append(current_group)

    return ["\n".join(b.text for b in g) for g in groups]


async def structure_pages(raw_pages: list[RawPage], document_id: UUID) -> list[Page]:
    pages: list[Page] = []

    for raw_page in raw_pages:
        if not raw_page.raw_text.strip() and not raw_page.bounding_boxes:
            pages.append(
                Page(
                    page_number=raw_page.page_number,
                    raw_text=raw_page.raw_text,
                    content_blocks=[],
                    ocr_confidence=raw_page.ocr_confidence,
                    ocr_engine=raw_page.ocr_engine,
                    bounding_boxes=raw_page.bounding_boxes,
                )
            )
            continue

        median_h = _median_bbox_height(raw_page.bounding_boxes)
        text_groups = _merge_adjacent_bboxes(raw_page.bounding_boxes)
        if not text_groups:
            text_groups = [p for p in raw_page.raw_text.split("\n\n") if p.strip()]

        content_blocks: list[ContentBlock] = []
        current_heading: str | None = None

        for seq, text in enumerate(text_groups):
            text = _nfc_normalize(text.strip())
            if not text:
                continue

            matching_bbox = None
            for bb in raw_page.bounding_boxes:
                if bb.text.strip() and text.startswith(bb.text.strip()):
                    matching_bbox = bb
                    break

            block_type = _detect_block_type(text, matching_bbox, median_h)

            if block_type == BlockType.HEADING:
                current_heading = text

            content_blocks.append(
                ContentBlock(
                    block_id=uuid4(),
                    block_type=block_type,
                    content=text,
                    page_number=raw_page.page_number,
                    sequence_order=seq,
                    parent_heading=current_heading,
                    confidence=raw_page.ocr_confidence,
                )
            )

        pages.append(
            Page(
                page_number=raw_page.page_number,
                raw_text=raw_page.raw_text,
                content_blocks=content_blocks,
                ocr_confidence=raw_page.ocr_confidence,
                ocr_engine=raw_page.ocr_engine,
                bounding_boxes=raw_page.bounding_boxes,
            )
        )

    return pages
