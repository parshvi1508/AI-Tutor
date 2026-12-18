from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.models.chunk import Chunk
from src.models.document import (
    BlockType,
    ContentBlock,
    OcrEngine,
    Page,
    ProcessingStatus,
    TextbookDocument,
)
from src.models.query import QueryRequest
from src.models.voice import TTSRequest
from src.ocr.validator import validate_document


def _make_page(page_num: int, text: str = "Some content") -> Page:
    return Page(
        page_number=page_num,
        raw_text=text,
        ocr_confidence=None,
        ocr_engine=OcrEngine.PYMUPDF_TEXT_LAYER,
    )


def _make_doc(pages: list[Page] | None = None, total: int = 1) -> TextbookDocument:
    if pages is None:
        pages = [_make_page(i + 1) for i in range(total)]
    return TextbookDocument(
        document_id=uuid4(),
        filename="test.pdf",
        total_pages=total,
        checksum_sha256="abc123",
        pages=pages,
    )


class TestDocumentValidation:
    def test_valid_single_page(self):
        doc = _make_doc(total=1)
        valid, errors = validate_document(doc)
        assert valid
        assert errors == []

    def test_valid_multi_page(self):
        doc = _make_doc(total=5)
        valid, errors = validate_document(doc)
        assert valid
        assert errors == []

    def test_missing_page(self):
        pages = [_make_page(1), _make_page(3)]
        doc = _make_doc(pages=pages, total=3)
        valid, errors = validate_document(doc)
        assert not valid
        assert any("Missing pages" in e for e in errors)

    def test_extra_page(self):
        pages = [_make_page(1), _make_page(2), _make_page(99)]
        doc = _make_doc(pages=pages, total=2)
        valid, errors = validate_document(doc)
        assert not valid
        assert any("Unexpected pages" in e for e in errors)

    def test_bad_schema_version(self):
        doc = _make_doc(total=1)
        doc.schema_version = "not-semver"
        valid, errors = validate_document(doc)
        assert not valid
        assert any("schema_version" in e for e in errors)

    def test_empty_content_block(self):
        page = _make_page(1)
        page.content_blocks = [
            ContentBlock(
                block_type=BlockType.PARAGRAPH,
                content="   ",
                page_number=1,
                sequence_order=0,
                confidence=1.0,
            )
        ]
        doc = _make_doc(pages=[page], total=1)
        valid, errors = validate_document(doc)
        assert not valid
        assert any("Empty content" in e for e in errors)

    def test_block_page_mismatch(self):
        page = _make_page(1)
        page.content_blocks = [
            ContentBlock(
                block_type=BlockType.PARAGRAPH,
                content="Real content",
                page_number=5,
                sequence_order=0,
                confidence=1.0,
            )
        ]
        doc = _make_doc(pages=[page], total=1)
        valid, errors = validate_document(doc)
        assert not valid
        assert any("page_number" in e for e in errors)


class TestPydanticSchemas:
    def test_query_request_min_length(self):
        with pytest.raises(ValidationError):
            QueryRequest(document_id=uuid4(), query="")

    def test_query_request_max_length(self):
        with pytest.raises(ValidationError):
            QueryRequest(document_id=uuid4(), query="x" * 2001)

    def test_query_request_defaults(self):
        q = QueryRequest(document_id=uuid4(), query="What is X?")
        assert q.top_k == 10

    def test_chunk_requires_source_pages(self):
        with pytest.raises(ValidationError):
            Chunk(
                document_id=uuid4(),
                content="text",
                token_count=5,
                source_pages=[],
                source_block_ids=[uuid4()],
                chunk_index=0,
            )

    def test_tts_request_max_length(self):
        with pytest.raises(ValidationError):
            TTSRequest(text="x" * 5001)

    def test_tts_request_empty(self):
        with pytest.raises(ValidationError):
            TTSRequest(text="")

    def test_processing_status_enum(self):
        assert ProcessingStatus.PENDING.value == "pending"
        assert ProcessingStatus.COMPLETED.value == "completed"
