from uuid import uuid4

import pytest

from src.indexing.chunker import (
    MAX_CHUNK_TOKENS,
    MIN_CHUNK_TOKENS,
    _count_tokens,
    _split_by_tokens,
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

    @pytest.mark.asyncio
    async def test_tiny_trailing_section_not_merged_into_unrelated_heading(self):
        # A short section (e.g. "## Summary") right after a large, unrelated
        # one must stay its own chunk with its own heading, not get folded
        # into the chapter before it just because it's under MIN_CHUNK_TOKENS.
        big_content = "This is dense chapter content with real substance. " * 80
        blocks = [
            _block("Chapter 1", BlockType.HEADING, page=1, seq=0),
            ContentBlock(
                block_type=BlockType.PARAGRAPH,
                content=big_content,
                page_number=1,
                sequence_order=1,
                parent_heading="Chapter 1",
                confidence=1.0,
            ),
            _block("Summary", BlockType.HEADING, page=2, seq=2),
            ContentBlock(
                block_type=BlockType.PARAGRAPH,
                content="Tiny summary.",
                page_number=2,
                sequence_order=3,
                parent_heading="Summary",
                confidence=1.0,
            ),
        ]
        chunks = await chunk_document(uuid4(), blocks)
        headings = {c.parent_heading for c in chunks}
        assert "Chapter 1" in headings
        assert "Summary" in headings

    @pytest.mark.asyncio
    async def test_oversized_block_without_sentence_boundaries_still_splits(self):
        # No ". "-then-capital pattern anywhere, so _split_at_sentences alone
        # would return the whole thing as one unsplit, oversized part; the
        # token-window backstop must still cap it.
        long_text = ", ".join(f"item{i}" for i in range(2000))
        blocks = [_block(long_text)]
        chunks = await chunk_document(uuid4(), blocks)
        for chunk in chunks:
            assert chunk.token_count <= MAX_CHUNK_TOKENS + MIN_CHUNK_TOKENS


class TestSplitByTokens:
    def test_short_text_unsplit(self):
        assert _split_by_tokens("hello world", 100) == ["hello world"]

    def test_splits_on_token_windows(self):
        text = " ".join(f"word{i}" for i in range(500))
        parts = _split_by_tokens(text, 100)
        assert len(parts) > 1
        for part in parts:
            assert _count_tokens(part) <= 100
