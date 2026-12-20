"""Token measurements in the embedding model's own tokenizer.

The embedder silently drops everything past its limit, and tiktoken counts up
to a quarter fewer tokens for the same text, so it cannot enforce that limit.
"""

import itertools
from functools import lru_cache
from typing import Any

from src.config import settings


@lru_cache(maxsize=1)
def _tokenizer() -> Any:
    from huggingface_hub import hf_hub_download
    from tokenizers import Tokenizer

    from src.indexing.onnx_backend import ONNX_FILES

    repo, _ = ONNX_FILES[settings.EMBEDDING_MODEL]
    tokenizer = Tokenizer.from_file(hf_hub_download(repo, "tokenizer.json"))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    return tokenizer


def _offsets(text: str) -> list[tuple[int, int]]:
    offsets: list[tuple[int, int]] = _tokenizer().encode(text, add_special_tokens=False).offsets
    return offsets


def embedding_tokens(text: str) -> int:
    return len(_offsets(text))


def split_by_tokens(text: str, max_tokens: int) -> list[str]:
    """Cuts the original text at token edges, so every character is kept."""
    starts = [start for start, _ in _offsets(text)][::max_tokens]
    if len(starts) <= 1:
        return [text]
    edges = [0, *starts[1:], len(text)]
    return [text[a:b] for a, b in itertools.pairwise(edges)]


def last_tokens(text: str, count: int) -> str:
    offsets = _offsets(text)
    return text if len(offsets) <= count else text[offsets[-count][0] :]
