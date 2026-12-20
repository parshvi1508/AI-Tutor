import itertools
import re
import unicodedata
from uuid import UUID, uuid5

from src.models.document import BlockType, BoundingBox, ContentBlock, OcrEngine, Page, RawPage
from src.ocr.layout import (
    LARGE_TEXT_RATIO,
    LIST_MARKER,
    body_size,
    group_rows,
    read_table,
    row_to_lines,
    running_lines,
    text_size,
    without_running_lines,
)

# OCR gives box heights, not font sizes, and those vary with ascenders.
LARGE_BOX_RATIO = 1.3
MAX_HEADING_CHARS = 200
MAX_PLAIN_HEADING_CHARS = 80
MAX_EQUATION_WORDS = 5

_NUMBERED_HEADING = re.compile(r"^(?:(?:chapter|unit|section|appendix)\s+[\dIVXA-Z]+\b|\d+(?:\.\d+)+\.?\s+[A-Z])", re.I)
_MATH_PATTERN = re.compile(
    r"[\u2200-\u22FF\u2A00-\u2AFF\u0391-\u03C9]"
    r"|\\(?:frac|sqrt|sum|int|lim|infty|alpha|beta|gamma|delta)\b"
)
_PROSE_WORD = re.compile(r"(?<!\\)\b[A-Za-z]{3,}")


def _detect_block_type(text: str) -> BlockType:
    lines = [line for line in text.split("\n") if line.strip()]
    # A Greek letter inside a sentence does not make the paragraph an equation.
    if _MATH_PATTERN.search(text) and len(_PROSE_WORD.findall(text)) <= MAX_EQUATION_WORDS:
        return BlockType.EQUATION
    if len(lines) >= 2:
        if all(line.count("\t") >= 2 for line in lines) or all(line.count("|") >= 2 for line in lines):
            return BlockType.TABLE
        if LIST_MARKER.match(lines[0]) and sum(bool(LIST_MARKER.match(line)) for line in lines) >= 2:
            return BlockType.LIST
    return BlockType.PARAGRAPH


def _same_paragraph(upper: BoundingBox, lower: BoundingBox) -> bool:
    if upper.block is not None and upper.block != lower.block:
        return False
    # Moving back up the page means a new column.
    return lower.y > upper.y - upper.h / 2 and lower.y - (upper.y + upper.h) < upper.h


def _is_heading(line: BoundingBox, body: float, alone: bool) -> bool:
    text = line.text.strip()
    if not 2 <= len(text) <= MAX_HEADING_CHARS or not any(c.isalpha() for c in text):
        return False
    ratio = LARGE_TEXT_RATIO if line.font_size else LARGE_BOX_RATIO
    if body > 0 and text_size(line) >= body * ratio:
        return True
    if not alone or len(text) > MAX_PLAIN_HEADING_CHARS or text[-1] in ".,;:":
        return False
    return line.bold or bool(_NUMBERED_HEADING.match(text))


def _group_lines(lines: list[BoundingBox], body: float) -> list[tuple[BlockType, str]]:
    """Splits lines into headings and paragraphs. A heading never shares a
    block with the text under it, however close together they are set."""
    joined = [_same_paragraph(a, b) for a, b in itertools.pairwise(lines)]
    headings = [_is_heading(line, body, alone=not any(joined[max(i - 1, 0) : i + 1])) for i, line in enumerate(lines)]
    groups: list[list[int]] = []
    for i, line in enumerate(lines):
        continues = i > 0 and joined[i - 1] and headings[i] == headings[i - 1]
        if continues and headings[i]:
            continues = abs(text_size(line) - text_size(lines[i - 1])) < 0.05 * text_size(line)
        if continues:
            groups[-1].append(i)
        else:
            groups.append([i])

    blocks: list[tuple[BlockType, str]] = []
    for group in groups:
        texts = [lines[i].text.strip() for i in group]
        if headings[group[0]]:
            blocks.append((BlockType.HEADING, " ".join(texts)))
        else:
            text = "\n".join(texts)
            blocks.append((_detect_block_type(text), text))
    return blocks


def _blocks_from_boxes(boxes: list[BoundingBox], body: float) -> list[tuple[BlockType, str]]:
    blocks: list[tuple[BlockType, str]] = []
    lines: list[BoundingBox] = []
    rows = group_rows(boxes)
    i = 0
    while i < len(rows):
        table, end = read_table(rows, i)
        if table:
            blocks += [*_group_lines(lines, body), (BlockType.TABLE, table)]
            lines, i = [], end
        else:
            lines += row_to_lines(rows[i])
            i += 1
    return blocks + _group_lines(lines, body)


def _blocks_from_text(raw_text: str) -> list[tuple[BlockType, str]]:
    return [(_detect_block_type(p), p) for p in raw_text.split("\n\n") if p.strip()]


def _block_id(document_id: UUID, page_number: int, sequence: int, text: str) -> UUID:
    """The same document structured the same way always yields the same IDs, so
    anything that refers to a block survives reprocessing."""
    return uuid5(document_id, f"block:{page_number}:{sequence}:{text}")


async def structure_pages(raw_pages: list[RawPage], document_id: UUID) -> list[Page]:
    # Measured per engine: text layers are in points, OCR boxes in pixels.
    body: dict[OcrEngine, float] = {}
    running: dict[OcrEngine, set[tuple[str, int]]] = {}
    for engine in {p.ocr_engine for p in raw_pages}:
        group = [p for p in raw_pages if p.ocr_engine == engine]
        body[engine] = body_size([b for p in group for b in p.bounding_boxes])
        running[engine] = running_lines(group, body[engine])

    pages: list[Page] = []
    current_heading: str | None = None  # carries over: sections span pages
    for raw in raw_pages:
        size = body[raw.ocr_engine]
        boxes = without_running_lines(raw, running[raw.ocr_engine], size)
        found = _blocks_from_boxes(boxes, size) if raw.bounding_boxes else _blocks_from_text(raw.raw_text)
        content_blocks: list[ContentBlock] = []
        for sequence, (block_type, text) in enumerate(found):
            text = unicodedata.normalize("NFC", text.strip())
            if not text:
                continue
            if block_type == BlockType.HEADING:
                current_heading = text
            content_blocks.append(
                ContentBlock(
                    block_id=_block_id(document_id, raw.page_number, sequence, text),
                    block_type=block_type,
                    content=text,
                    page_number=raw.page_number,
                    sequence_order=sequence,
                    parent_heading=current_heading,
                    confidence=raw.ocr_confidence,
                )
            )
        pages.append(Page(**raw.model_dump(), content_blocks=content_blocks))
    return pages
