"""Page geometry: turns positioned text boxes into rows, tables and lines.

Works from coordinates only, so it applies to text-layer and OCR pages alike.
"""

import re
import statistics
from collections import Counter

from src.models.document import BoundingBox, RawPage
from src.ocr.tables import rows_to_markdown

MIN_TABLE_ROWS = 3
# Longer cells are more likely two columns of prose read side by side.
MAX_MEDIAN_CELL_CHARS = 40
MIN_RUNNING_PAGES = 3
MIN_BOXES_FOR_RUNNING_LINES = 5
LARGE_TEXT_RATIO = 1.15

LIST_MARKER = re.compile(r"^\s*(?:[-•*▪‣]|\(?\d{1,3}[.)]|\(?[a-z][.)])(?:\s+|$)")


def text_size(box: BoundingBox) -> float:
    return box.font_size or box.h


def body_size(boxes: list[BoundingBox]) -> float:
    """The size most characters are set in. Weighted by length, so a page of
    many short headings does not pass for body text."""
    sized = sorted((text_size(b), len(b.text)) for b in boxes if text_size(b) > 0)
    half = sum(chars for _, chars in sized) / 2
    seen = 0
    for size, chars in sized:
        seen += chars
        if seen >= half:
            return size
    return 0.0


def _running_key(box: BoundingBox) -> tuple[str, int]:
    return re.sub(r"\d+", "#", box.text.strip().lower()), round(box.y)


def _edge_boxes(page: RawPage, body: float) -> list[BoundingBox]:
    boxes = page.bounding_boxes
    if len(boxes) < MIN_BOXES_FOR_RUNNING_LINES:
        return []
    top, bottom = min(b.y for b in boxes), max(b.y for b in boxes)
    return [b for b in boxes if min(b.y - top, bottom - b.y) < 2 and text_size(b) < body * LARGE_TEXT_RATIO]


def running_lines(pages: list[RawPage], body: float) -> set[tuple[str, int]]:
    """Page headers, footers and page numbers: the same small text at the same
    height on several pages. They stay in raw_text; only the blocks omit them."""
    counts = Counter(key for page in pages for key in {_running_key(b) for b in _edge_boxes(page, body)})
    return {key for key, count in counts.items() if count >= MIN_RUNNING_PAGES}


def without_running_lines(page: RawPage, running: set[tuple[str, int]], body: float) -> list[BoundingBox]:
    dropped = [b for b in _edge_boxes(page, body) if _running_key(b) in running]
    return [b for b in page.bounding_boxes if b.text.strip() and not any(b is d for d in dropped)]


def group_rows(boxes: list[BoundingBox]) -> list[list[BoundingBox]]:
    """Joins consecutive boxes that sit side by side on one line."""
    rows: list[list[BoundingBox]] = []
    for box in boxes:
        if rows:
            prev = rows[-1][-1]
            offset = abs((box.y + box.h / 2) - (prev.y + prev.h / 2))
            if offset < min(box.h, prev.h) / 2 and box.x >= prev.x + prev.w - 1:
                rows[-1].append(box)
                continue
        rows.append([box])
    return rows


def _column_slots(row: list[BoundingBox], columns: list[tuple[float, float]]) -> list[int] | None:
    """The column each cell falls in, or None if the row does not fit them.
    Overlap rather than equal left edges, so centred and right-aligned cells fit."""
    slots: list[int] = []
    for cell in row:
        hits = [i for i, (left, right) in enumerate(columns) if cell.x < right and cell.x + cell.w > left]
        if len(hits) != 1 or hits[0] in slots:
            return None
        slots.append(hits[0])
    return slots


def _is_table(cells: list[list[str]]) -> bool:
    if len(cells) < MIN_TABLE_ROWS or all(LIST_MARKER.fullmatch(row[0]) for row in cells):
        return False
    return statistics.median(len(c) for row in cells for c in row if c) <= MAX_MEDIAN_CELL_CHARS


def read_table(rows: list[list[BoundingBox]], start: int) -> tuple[str, int]:
    """Markdown for a table beginning at rows[start], and the index after it.
    Returns ("", start) when there is none."""
    columns = [(c.x, c.x + c.w) for c in rows[start]]
    if len(columns) < 2:
        return "", start
    cells = [[c.text.strip() for c in rows[start]]]
    end = start + 1
    while end < len(rows):
        row, above = rows[end], rows[end - 1][0]
        gap = row[0].y - (above.y + above.h)
        slots = _column_slots(row, columns) if -above.h < gap < 2 * above.h else None
        # One cell alone continues a wrapped cell above it, unless it is in the
        # first column, where it is more likely the text after the table.
        if slots is None or slots == [0]:
            break
        if len(row) > 1:
            cells.append([""] * len(columns))
        for slot, cell in zip(slots, row, strict=True):
            cells[-1][slot] = f"{cells[-1][slot]} {cell.text.strip()}".strip()
            columns[slot] = (min(columns[slot][0], cell.x), max(columns[slot][1], cell.x + cell.w))
        end += 1
    return (rows_to_markdown(cells), end) if _is_table(cells) else ("", start)


def row_to_lines(row: list[BoundingBox]) -> list[BoundingBox]:
    """One line per row, unless a wide gap means the parts are unrelated."""
    lines = [row[0]]
    for box in row[1:]:
        prev = lines[-1]
        if box.x - (prev.x + prev.w) > 3 * prev.h:
            lines.append(box)
            continue
        top, bottom = min(prev.y, box.y), max(prev.y + prev.h, box.y + box.h)
        merged = {"text": f"{prev.text} {box.text}", "w": box.x + box.w - prev.x, "y": top, "h": bottom - top}
        lines[-1] = prev.model_copy(update={**merged, "bold": prev.bold and box.bold})
    return lines
