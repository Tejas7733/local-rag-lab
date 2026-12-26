"""Deterministic boundary-aware parent/child text chunker (Session 2B).

Pure functions: no DB, no embeddings, no randomness. Same text + config
always yields the same chunks. Chunk boundaries prefer paragraphs, then
sentences, then word boundaries, and never cut mid-word.
"""
import re
from dataclasses import dataclass, field

_SENTENCE_END = re.compile(r"""[.!?](?:["')\]]*)(?=\s|$)""")


@dataclass(frozen=True)
class ChunkConfig:
    """Deterministic chunking configuration, measured in characters."""

    parent_size: int = 1000
    parent_overlap: int = 200
    child_size: int = 600
    child_overlap: int = 120

    def __post_init__(self) -> None:
        if self.parent_size <= 0:
            raise ValueError("parent_size must be positive")
        if not 0 <= self.parent_overlap < self.parent_size:
            raise ValueError("parent_overlap must satisfy 0 <= parent_overlap < parent_size")
        if self.child_size <= 0:
            raise ValueError("child_size must be positive")
        if not 0 <= self.child_overlap < self.child_size:
            raise ValueError("child_overlap must satisfy 0 <= child_overlap < child_size")


@dataclass(frozen=True)
class ChildChunk:
    """A child chunk within a parent."""

    content: str
    char_start: int
    char_end: int
    token_count: int


@dataclass(frozen=True)
class ParentChunk:
    """A parent chunk with its child chunks."""

    content: str
    char_start: int
    char_end: int
    token_count: int
    children: tuple[ChildChunk, ...] = field(default_factory=tuple)


def _count_tokens(text: str) -> int:
    """Deterministic token count (whitespace-separated words)."""
    return len(text.split())


def _last_paragraph_break(text: str, start: int, end: int) -> int | None:
    idx = text.rfind("\n\n", start, end)
    return idx if idx > start else None


def _last_sentence_break(text: str, start: int, end: int) -> int | None:
    last = None
    for match in _SENTENCE_END.finditer(text, start, end):
        last = match.end()
    return last


def _last_word_break(text: str, start: int, end: int) -> int | None:
    for i in range(end - 1, start, -1):
        if text[i].isspace():
            return i
    return None


def _find_end(text: str, start: int, hard_end: int, overlap: int) -> int:
    """Choose a paragraph/sentence/word boundary near hard_end, never mid-word."""
    if hard_end >= len(text):
        return len(text)
    min_break = start + max(overlap + 1, (hard_end - start) // 2)
    for finder in (
        _last_paragraph_break,
        _last_sentence_break,
        _last_word_break,
    ):
        candidate = finder(text, min_break, hard_end)
        if candidate is not None:
            return candidate
    # Small/fragmentary text: accept any boundary that still guarantees progress.
    for finder in (
        _last_paragraph_break,
        _last_sentence_break,
        _last_word_break,
    ):
        candidate = finder(text, start + overlap + 1, hard_end)
        if candidate is not None:
            return candidate
    candidate = _last_word_break(text, start, hard_end)
    return candidate if candidate is not None else hard_end


def _trim_bounds(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _snap_start(text: str, pos: int, end: int) -> int:
    """Advance pos to the start of the next word, never into a word."""
    if 0 < pos < len(text) and not text[pos].isspace() and not text[pos - 1].isspace():
        while pos < end and not text[pos].isspace():
            pos += 1
    while pos < end and text[pos].isspace():
        pos += 1
    return pos


def _windows(text: str, size: int, overlap: int):
    """Yield boundary-aware (start, end) windows with up to `overlap` chars overlap."""
    n = len(text)
    if n == 0:
        return
    start = 0
    while start < n:
        hard_end = min(start + size, n)
        reached_end = hard_end >= n
        end = _find_end(text, start, hard_end, overlap)
        start, end = _trim_bounds(text, start, end)
        if end <= start:
            start = end
            continue
        yield start, end
        if reached_end or end >= n:
            break
        next_start = _snap_start(text, max(start + 1, end - overlap), end)
        if next_start <= start:
            next_start = start + 1
        if next_start >= end:
            next_start = end
        start = next_start


def chunk_document(text: str, config: ChunkConfig) -> list[ParentChunk]:
    """Split text into parent chunks, each containing child chunks.

    Pure and deterministic. Empty text returns an empty list.
    """
    parents: list[ParentChunk] = []
    for p_start, p_end in _windows(text, config.parent_size, config.parent_overlap):
        p_content = text[p_start:p_end]
        children: list[ChildChunk] = []
        for c_start, c_end in _windows(p_content, config.child_size, config.child_overlap):
            c_content = p_content[c_start:c_end]
            children.append(
                ChildChunk(
                    content=c_content,
                    char_start=p_start + c_start,
                    char_end=p_start + c_end,
                    token_count=_count_tokens(c_content),
                )
            )
        parents.append(
            ParentChunk(
                content=p_content,
                char_start=p_start,
                char_end=p_end,
                token_count=_count_tokens(p_content),
                children=tuple(children),
            )
        )
    return parents
