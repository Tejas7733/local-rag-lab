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
        {"parent_size": 0, "parent_overlap": 0},
        {"parent_size": 10, "parent_overlap": 10},
        {"child_size": 5, "child_overlap": 5},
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


def _prose_fixture() -> str:
    sentence = "Retrieval combines dense vectors with lexical matching signals. "
    paragraph = sentence * 8
    return (paragraph + "\n\n") * 4


def _assert_no_mid_word_cuts(text: str, config: ChunkConfig) -> None:
    parents = chunk_document(text, config)
    assert parents
    for parent in parents:
        assert parent.content == text[parent.char_start : parent.char_end]
        if parent.char_start > 0:
            assert text[parent.char_start - 1].isspace() or text[parent.char_start].isspace() or (
                not (text[parent.char_start - 1].isalnum() and text[parent.char_start].isalnum())
            )
        if parent.char_end < len(text):
            assert not (
                text[parent.char_end - 1].isalnum() and text[parent.char_end].isalnum()
            )
        for child in parent.children:
            assert child.content == text[child.char_start : child.char_end]
            assert parent.char_start <= child.char_start
            assert child.char_end <= parent.char_end
            if child.char_start > 0:
                assert not (
                    text[child.char_start - 1].isalnum()
                    and text[child.char_start].isalnum()
                )
            if child.char_end < len(text):
                assert not (
                    text[child.char_end - 1].isalnum() and text[child.char_end].isalnum()
                )


def test_boundary_aware_no_mid_word_cuts():
    text = _prose_fixture()
    config = ChunkConfig(parent_size=1000, parent_overlap=200, child_size=600, child_overlap=120)
    _assert_no_mid_word_cuts(text, config)
    # Also exercise small budgets where multiple children/parents are created.
    small = ChunkConfig(parent_size=1000, parent_overlap=200, child_size=200, child_overlap=40)
    _assert_no_mid_word_cuts(text, small)


def test_boundary_aware_prefers_sentence_endings():
    text = _prose_fixture()
    config = ChunkConfig(parent_size=500, parent_overlap=100, child_size=200, child_overlap=40)
    parents = chunk_document(text, config)
    children = [c for p in parents for c in p.children]
    assert len(children) > 2
    for child in children:
        assert child.content.endswith(".") or len(child.content.strip()) < 40


def test_boundary_aware_code_text_word_fallback():
    text = "alpha_beta_gamma_delta " * 40
    config = ChunkConfig(parent_size=300, parent_overlap=50, child_size=120, child_overlap=20)
    parents = chunk_document(text, config)
    assert parents
    for parent in parents:
        assert parent.content == text[parent.char_start : parent.char_end]
        for child in parent.children:
            assert child.content == text[child.char_start : child.char_end]
            assert child.content[0] != " "
            assert child.content[-1] != " "
