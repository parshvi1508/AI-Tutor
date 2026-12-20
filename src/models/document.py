from datetime import datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ProcessingStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class OcrEngine(str, Enum):
    SURYA = "surya"
    PYMUPDF_TEXT_LAYER = "pymupdf_text_layer"


class BlockType(str, Enum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    TABLE = "table"
    EQUATION = "equation"
    LIST = "list"
    FIGURE_CAPTION = "figure_caption"


class BoundingBox(BaseModel):
    x: float
    y: float
    w: float
    h: float
    text: str
    # Known for text-layer pages only.
    font_size: float | None = None
    bold: bool = False
    block: int | None = None


class ContentBlock(BaseModel):
    block_id: UUID = Field(default_factory=uuid4)
    block_type: BlockType
    content: str = Field(min_length=1)
    page_number: int = Field(ge=1)
    sequence_order: int = Field(ge=0)
    parent_heading: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class Page(BaseModel):
    page_number: int = Field(ge=1)
    raw_text: str
    content_blocks: list[ContentBlock] = Field(default_factory=list)
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    ocr_engine: OcrEngine
    bounding_boxes: list[BoundingBox] = Field(default_factory=list)


class RawPage(BaseModel):
    page_number: int = Field(ge=1)
    raw_text: str
    bounding_boxes: list[BoundingBox] = Field(default_factory=list)
    ocr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    ocr_engine: OcrEngine


class TextbookDocument(BaseModel):
    schema_version: str = "1.0.0"
    document_id: UUID = Field(default_factory=uuid4)
    filename: str
    upload_timestamp: datetime = Field(default_factory=datetime.now)
    total_pages: int = Field(ge=0)
    processing_status: ProcessingStatus = ProcessingStatus.PENDING
    checksum_sha256: str
    pages: list[Page] = Field(default_factory=list)


class DocumentStatus(BaseModel):
    document_id: UUID
    status: ProcessingStatus
    total_pages: int | None = None
    chunks_count: int | None = None
    error_message: str | None = None
    created_at: datetime


class DocumentSummary(BaseModel):
    document_id: UUID
    filename: str
    status: ProcessingStatus
    total_pages: int | None = None
    created_at: datetime
