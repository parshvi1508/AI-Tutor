import re
from uuid import UUID, uuid4

import tiktoken

from src.models.chunk import Chunk
from src.models.document import BlockType, ContentBlock

TARGET_MIN = 300
TARGET_MAX = 700
OVERLAP_TOKENS = 75
MIN_CHUNK_TOKENS = 100
MAX_CHUNK_TOKENS = 800

_encoder = tiktoken.get_encoding("cl100k_base")

# Sentence-boundary heuristic. Works for scripts with a Latin-style
# period-space-then-capital pattern; it simply never matches in text with no
# such pattern (CJK, Devanagari, run-on equation/list text, text using "。"
# instead of ". ") — in that case `_split_at_sentences` returns the text as
# one unsplit part, which can still exceed MAX_CHUNK_TOKENS. _split_by_tokens
# below is the Unicode-safe hard backstop for exactly that case: it operates
# on token boundaries via tiktoken, not on script-specific punctuation.
_SENTENCE_SPLIT = re.compile(r"(?<=\. )(?=[A-Z])")


def _count_tokens(text: str) -> int:
    return len(_encoder.encode(text))


def _split_by_tokens(text: str, max_tokens: int) -> list[str]:
    """Hard, script-agnostic split on raw token windows (same encode/decode
    technique as _get_overlap_text), used as a backstop when sentence
    splitting leaves a part still over the model's token limit."""
    tokens = _encoder.encode(text)
    if len(tokens) <= max_tokens:
        return [text]
    return [_encoder.decode(tokens[i : i + max_tokens]) for i in range(0, len(tokens), max_tokens)]


def _split_at_sentences(text: str, max_tokens: int) -> list[str]:
    sentences = _SENTENCE_SPLIT.split(text)
    parts: list[str] = []
    current: list[str] = []
    current_tokens = 0

    for sent in sentences:
        sent_tokens = _count_tokens(sent)
        if current and current_tokens + sent_tokens > max_tokens:
            parts.append("".join(current))
            current = [sent]
            current_tokens = sent_tokens
        else:
            current.append(sent)
            current_tokens += sent_tokens

    if current:
        parts.append("".join(current))

    # Backstop: a single "sentence" (or the whole text, if no sentence
    # boundary was found at all) can still exceed max_tokens.
    final_parts: list[str] = []
    for part in parts:
        if _count_tokens(part) > max_tokens:
            final_parts.extend(_split_by_tokens(part, max_tokens))
        else:
            final_parts.append(part)
    return final_parts


def _get_overlap_text(text: str, num_tokens: int) -> str:
    tokens = _encoder.encode(text)
    if len(tokens) <= num_tokens:
        return text
    decoded: str = _encoder.decode(tokens[-num_tokens:])
    return decoded


def _should_not_split_from_context(block: ContentBlock) -> bool:
    return block.block_type in (BlockType.EQUATION, BlockType.TABLE)


def _group_blocks_by_heading(
    blocks: list[ContentBlock],
) -> list[list[ContentBlock]]:
    groups: list[list[ContentBlock]] = []
    current: list[ContentBlock] = []

    for block in blocks:
        if block.block_type == BlockType.HEADING and current:
            groups.append(current)
            current = [block]
        else:
            current.append(block)

    if current:
        groups.append(current)
    return groups


def _blocks_to_text(blocks: list[ContentBlock]) -> str:
    return "\n\n".join(b.content for b in blocks)


def _collect_metadata(
    blocks: list[ContentBlock],
) -> tuple[list[int], list[UUID], str | None]:
    pages = sorted({b.page_number for b in blocks})
    block_ids = [b.block_id for b in blocks]
    heading = next((b.parent_heading for b in blocks if b.parent_heading), None)
    return pages, block_ids, heading


async def chunk_document(document_id: UUID, blocks: list[ContentBlock]) -> list[Chunk]:
    if not blocks:
        return []

    groups = _group_blocks_by_heading(blocks)
    # group_index travels alongside each raw chunk so the tiny-chunk merge
    # pass below can tell which heading group it came from, and refuse to
    # merge two chunks from different groups together.
    raw_chunks: list[tuple[str, list[ContentBlock], int]] = []

    for group_index, group in enumerate(groups):
        total_tokens = _count_tokens(_blocks_to_text(group))

        if total_tokens <= TARGET_MAX:
            raw_chunks.append((_blocks_to_text(group), group, group_index))
            continue

        current_blocks: list[ContentBlock] = []
        current_tokens = 0

        for block in group:
            block_tokens = _count_tokens(block.content)

            if block_tokens > MAX_CHUNK_TOKENS:
                if current_blocks:
                    raw_chunks.append((_blocks_to_text(current_blocks), current_blocks, group_index))
                    current_blocks = []
                    current_tokens = 0

                parts = _split_at_sentences(block.content, TARGET_MAX)
                for part in parts:
                    raw_chunks.append((part, [block], group_index))
                continue

            if current_tokens + block_tokens > TARGET_MAX and current_blocks:
                raw_chunks.append((_blocks_to_text(current_blocks), current_blocks, group_index))
                current_blocks = []
                current_tokens = 0

            current_blocks.append(block)
            current_tokens += block_tokens

        if current_blocks:
            raw_chunks.append((_blocks_to_text(current_blocks), current_blocks, group_index))

    chunks: list[Chunk] = []
    chunk_group_ids: list[int] = []
    prev_text: str | None = None

    for idx, (text, source_blocks, group_index) in enumerate(raw_chunks):
        if prev_text and OVERLAP_TOKENS > 0:
            overlap = _get_overlap_text(prev_text, OVERLAP_TOKENS)
            text = overlap + "\n\n" + text

        token_count = _count_tokens(text)
        pages, block_ids, heading = _collect_metadata(source_blocks)

        chunks.append(
            Chunk(
                chunk_id=uuid4(),
                document_id=document_id,
                content=text,
                token_count=token_count,
                source_pages=pages,
                source_block_ids=block_ids,
                parent_heading=heading,
                chunk_index=idx,
            )
        )
        chunk_group_ids.append(group_index)
        prev_text = text

    # Merge tiny trailing chunks — but never across a heading-group boundary,
    # or a short section (e.g. "## Summary") would get folded into the
    # unrelated section before it, corrupting both its content and its
    # parent_heading/page metadata.
    merged: list[Chunk] = []
    merged_group_ids: list[int] = []
    for chunk, group_index in zip(chunks, chunk_group_ids, strict=True):
        if merged and chunk.token_count < MIN_CHUNK_TOKENS and merged_group_ids[-1] == group_index:
            prev = merged[-1]
            combined = prev.content + "\n\n" + chunk.content
            merged[-1] = prev.model_copy(
                update={
                    "content": combined,
                    "token_count": _count_tokens(combined),
                    "source_pages": sorted(set(prev.source_pages) | set(chunk.source_pages)),
                    "source_block_ids": prev.source_block_ids + chunk.source_block_ids,
                }
            )
        else:
            merged.append(chunk)
            merged_group_ids.append(group_index)

    # Re-index after merge
    for i, chunk in enumerate(merged):
        merged[i] = chunk.model_copy(update={"chunk_index": i})

    return merged
