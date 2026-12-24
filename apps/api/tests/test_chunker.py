"""Tests for the deterministic parent/child chunker (Session 2B)."""
from app.services.chunker import ChildChunk, ChunkConfig, ParentChunk, chunk_document


def _long_text() -> str:
    return "word " * 5000


def test_deterministic():
    text = _long_text()
    config = ChunkConfig()
    assert chunk_document(text, config) == chunk_document(text, config)


def test_empty_text_returns_none():
    assert chunk_document("", ChunkConfig()) == []


def test_parent_char_bounds():
    text = _long_text()
    config = ChunkConfig(parent_size=1000, parent_overlap=200)
    parents = chunk_document(text, config)
    assert parents, "expected at least one parent"
    first = parents[0]
    assert first.char_start == 0
    assert first.char_end <= len(text)
    assert first.content == text[first.char_start:first.char_end]


def test_parent_overlap():
    text = _long_text()
    config = ChunkConfig(parent_size=1000, parent_overlap=200)
    parents = chunk_document(text, config)
    if len(parents) > 1:
        prev = parents[0]
        curr = parents[1]
        assert curr.char_start <= prev.char_end
        overlap_chars = prev.char_end - curr.char_start
        assert overlap_chars > 0


def test_child_char_bounds_within_parent():
    text = _long_text()
    config = ChunkConfig(parent_size=1000, parent_overlap=200, child_size=200, child_overlap=40)
    parents = chunk_document(text, config)
    assert parents
    parent = parents[0]
    for child in parent.children:
        assert parent.char_start <= child.char_start
        assert child.char_end <= parent.char_end
        assert child.content == text[child.char_start:child.char_end]


def test_child_overlap():
    text = _long_text()
    config = ChunkConfig(parent_size=1000, parent_overlap=200, child_size=200, child_overlap=40)
    parents = chunk_document(text, config)
    assert parents
    children = parents[0].children
    if len(children) > 1:
        prev = children[0]
        curr = children[1]
        assert curr.char_start <= prev.char_end
        assert prev.char_end - curr.char_start > 0


def test_token_count_deterministic():
    text = "one two three four five"
    parents = chunk_document(text, ChunkConfig(parent_size=10, parent_overlap=2))
    assert parents
    # each child token count equals whitespace word count of its content
    for p in parents:
        for c in p.children:
            assert c.token_count == len(c.content.split())


def test_invalid_config_raises():
    invalid = [
        dict(parent_size=0, parent_overlap=0),
        dict(parent_size=10, parent_overlap=10),
        dict(child_size=5, child_overlap=5),
    ]
    for kwargs in invalid:
        try:
            config = ChunkConfig(**kwargs)
            chunk_document("some text here", config)
        except ValueError:
            continue
        else:
            raise AssertionError(f"expected ValueError for {kwargs}")


def test_child_chunk_and_parent_chunk_types():
    text = "alpha beta gamma delta epsilon"
    parents = chunk_document(text, ChunkConfig(parent_size=100, parent_overlap=10))
    assert parents and isinstance(parents[0], ParentChunk)
    if parents[0].children:
        assert isinstance(parents[0].children[0], ChildChunk)
