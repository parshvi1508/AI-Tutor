import re
from collections import Counter
from dataclasses import dataclass, field
from uuid import UUID, uuid5

import tiktoken

from src.indexing.tokens import embedding_tokens, last_tokens, split_by_tokens
from src.models.chunk import Chunk
from src.models.document import BlockType, ContentBlock

# All limits are in the embedding model's tokens. It reads 512, of which the
# "passage: " prefix and special tokens take a few.
MAX_CHUNK_TOKENS = 500
TARGET_MAX = 430
OVERLAP_TOKENS = 60
MIN_CHUNK_TOKENS = 100

# token_count stays in tiktoken units: the LLM context budget is kept in them.
_encoder = tiktoken.get_encoding("cl100k_base")


def _split_by_tokens(text: str, max_tokens: int) -> list[str]:
    """Tiktoken-based splitting, kept for tests and token_count consistency."""
    tokens = _encoder.encode(text)
    if len(tokens) <= max_tokens:
        return [text]
    return [_encoder.decode(tokens[i : i + max_tokens]) for i in range(0, len(tokens), max_tokens)]


# Never matches in scripts without Latin punctuation and capitals; text it
# cannot divide falls through to split_by_tokens.
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?]\s)(?=[A-Z])")


@dataclass
class _Piece:
    """Text that stays together, with the block it came from."""

    text: str
    block: ContentBlock
    size: int


@dataclass
class _Draft:
    pieces: list[_Piece] = field(default_factory=list)

    @property
    def size(self) -> int:
        return sum(p.size for p in self.pieces)

    @property
    def only_headings(self) -> bool:
        return all(p.block.block_type == BlockType.HEADING for p in self.pieces)


def _count_tokens(text: str) -> int:
    return len(_encoder.encode(text))


def _pack(parts: list[str], max_tokens: int, joiner: str) -> list[str]:
    """Joins neighbouring parts for as long as they fit."""
    packed: list[str] = []
    used = 0
    for part in parts:
        size = embedding_tokens(part)
        if packed and used + size <= max_tokens:
            packed[-1] += joiner + part
            used += size
        else:
            packed.append(part)
            used = size
    return packed


def _split_at_sentences(text: str, max_tokens: int) -> list[str]:
    sentences = _pack(_SENTENCE_SPLIT.split(text), max_tokens, "")
    return [part for s in sentences for part in split_by_tokens(s, max_tokens)]


def _split_table(text: str, max_tokens: int) -> list[str]:
    """Splits between rows and repeats the header, so no part loses it."""
    lines = text.split("\n")
    has_header = len(lines) > 2 and set(lines[1]) <= set("| -:")
    header = "\n".join(lines[:2]) if has_header else ""
    room = max_tokens - embedding_tokens(header)
    if room < max_tokens // 2:
        return _split_at_sentences(text, max_tokens)
    rows = [part for line in lines[2 if has_header else 0 :] for part in split_by_tokens(line, room)]
    return [f"{header}\n{body}" if header else body for body in _pack(rows, room, "\n")]


def _to_pieces(block: ContentBlock) -> list[_Piece]:
    size = embedding_tokens(block.content)
    if size <= TARGET_MAX:
        return [_Piece(block.content, block, size)]
    split = _split_table if block.block_type == BlockType.TABLE else _split_at_sentences
    return [_Piece(t, block, embedding_tokens(t)) for t in split(block.content, TARGET_MAX) if t.strip()]


def _group_by_heading(blocks: list[ContentBlock]) -> list[list[ContentBlock]]:
    """One group per section. Headings with nothing between them (a chapter
    title, then its first section) stay with the text they introduce."""
    groups: list[list[ContentBlock]] = []
    for block in blocks:
        starts_section = block.block_type == BlockType.HEADING and any(
            b.block_type != BlockType.HEADING for b in (groups[-1] if groups else [])
        )
        if not groups or starts_section:
            groups.append([])
        groups[-1].append(block)
    return groups


def _overlap(previous: _Draft) -> list[_Piece]:
    """The end of the previous chunk's last block. Taken from one block so the
    repeated text keeps its own page and block in the new chunk's provenance."""
    last = previous.pieces[-1]
    if last.block.block_type in (BlockType.TABLE, BlockType.HEADING):
        return []
    text = last_tokens(last.text, OVERLAP_TOKENS)
    return [_Piece(text, last.block, embedding_tokens(text))]


def _draft_section(blocks: list[ContentBlock]) -> list[_Draft]:
    pieces = [piece for block in blocks for piece in _to_pieces(block)]
    drafts = [_Draft()]
    for i, piece in enumerate(pieces):
        draft = drafts[-1]
        # Stretch the limit rather than strand a heading or a few last words.
        stretch = draft.only_headings or (i == len(pieces) - 1 and piece.size < MIN_CHUNK_TOKENS)
        if draft.pieces and draft.size + piece.size > (MAX_CHUNK_TOKENS if stretch else TARGET_MAX + OVERLAP_TOKENS):
            draft = _Draft(_overlap(draft))
            drafts.append(draft)
        draft.pieces.append(piece)
    return drafts


def _to_chunk(document_id: UUID, draft: _Draft, index: int, seen: Counter[str]) -> Chunk:
    blocks = [p.block for p in draft.pieces]
    content = "\n\n".join(p.text for p in draft.pieces)
    # Derived from the text, not the position, so reprocessing keeps the ID of
    # every chunk whose text did not change. `seen` tells repeats apart.
    chunk_id = uuid5(document_id, f"chunk:{seen[content]}:{content}")
    seen[content] += 1
    return Chunk(
        chunk_id=chunk_id,
        document_id=document_id,
        content=content,
        token_count=_count_tokens(content),
        source_pages=sorted({b.page_number for b in blocks}),
        source_block_ids=list(dict.fromkeys(b.block_id for b in blocks)),
        parent_heading=next((b.parent_heading for b in reversed(blocks) if b.parent_heading), None),
        chunk_index=index,
    )


async def chunk_document(document_id: UUID, blocks: list[ContentBlock]) -> list[Chunk]:
    drafts = [draft for group in _group_by_heading(blocks) for draft in _draft_section(group)]
    seen: Counter[str] = Counter()
    return [_to_chunk(document_id, draft, i, seen) for i, draft in enumerate(drafts) if draft.pieces]
