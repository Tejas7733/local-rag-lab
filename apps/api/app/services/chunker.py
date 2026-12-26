"""Deterministic parent/child text chunker (Session 2B).

Pure functions: no DB, no embeddings, no randomness. Same text + config
always yields the same chunks.
"""
from dataclasses import dataclass, field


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


def _windows(text: str, size: int, overlap: int):
    """Yield (start, end) char windows of `size` with `overlap`."""
    n = len(text)
    start = 0
    while start < n:
        end = min(start + size, n)
        yield start, end
        if end >= n:
            break
        start = end - overlap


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
