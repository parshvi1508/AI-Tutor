from uuid import uuid4

import pytest

from src.indexing.chunker import (
    MAX_CHUNK_TOKENS,
    MIN_CHUNK_TOKENS,
    _count_tokens,
    chunk_document,
)
from src.models.document import BlockType, ContentBlock


def _block(text: str, btype: BlockType = BlockType.PARAGRAPH, page: int = 1, seq: int = 0) -> ContentBlock:
    return ContentBlock(
        block_type=btype,
        content=text,
        page_number=page,
        sequence_order=seq,
        confidence=1.0,
    )


class TestTokenCounting:
    def test_counts_tokens(self):
        assert _count_tokens("hello") >= 1

    def test_empty_string(self):
        assert _count_tokens("") == 0


class TestChunkDocument:
    @pytest.mark.asyncio
    async def test_empty_blocks(self):
        result = await chunk_document(uuid4(), [])
        assert result == []

    @pytest.mark.asyncio
    async def test_single_small_block(self):
        blocks = [_block("Short paragraph about biology.")]
        chunks = await chunk_document(uuid4(), blocks)
        assert len(chunks) >= 1
        assert chunks[0].source_pages == [1]

    @pytest.mark.asyncio
    async def test_heading_groups(self):
        blocks = [
            _block("Chapter 1", BlockType.HEADING, page=1, seq=0),
            _block("Content for chapter one. " * 50, page=1, seq=1),
            _block("Chapter 2", BlockType.HEADING, page=2, seq=2),
            _block("Content for chapter two. " * 50, page=2, seq=3),
        ]
        chunks = await chunk_document(uuid4(), blocks)
        assert len(chunks) >= 2

    @pytest.mark.asyncio
    async def test_chunk_index_sequential(self):
        blocks = [_block(f"Paragraph {i}. " * 30, page=i + 1, seq=i) for i in range(5)]
        chunks = await chunk_document(uuid4(), blocks)
        for i, chunk in enumerate(chunks):
            assert chunk.chunk_index == i

    @pytest.mark.asyncio
    async def test_no_chunk_exceeds_max(self):
        long_text = "This is a sentence about science. " * 200
        blocks = [_block(long_text)]
        chunks = await chunk_document(uuid4(), blocks)
        for chunk in chunks:
            assert chunk.token_count <= MAX_CHUNK_TOKENS + MIN_CHUNK_TOKENS

    @pytest.mark.asyncio
    async def test_source_pages_populated(self):
        blocks = [
            _block("First page content.", page=1, seq=0),
            _block("Second page content.", page=2, seq=1),
        ]
        chunks = await chunk_document(uuid4(), blocks)
        all_pages = set()
        for c in chunks:
            all_pages.update(c.source_pages)
        assert 1 in all_pages or 2 in all_pages

    @pytest.mark.asyncio
    async def test_source_block_ids_populated(self):
        blocks = [_block("Some text here.")]
        chunks = await chunk_document(uuid4(), blocks)
        for chunk in chunks:
            assert len(chunk.source_block_ids) >= 1

    @pytest.mark.asyncio
    async def test_headings_only_document(self):
        blocks = [
            _block("Heading One", BlockType.HEADING, seq=0),
            _block("Heading Two", BlockType.HEADING, seq=1),
        ]
        chunks = await chunk_document(uuid4(), blocks)
        assert len(chunks) >= 1
