"""Tests for document text extraction (Session 2B)."""
import tempfile
from pathlib import Path

import pypdf
import pytest
from app.services.document_parser import (
    DocumentParseError,
    _strip_pdf_front_matter,
    parse_document,
)


@pytest.fixture
def corpus():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "note.txt").write_text("hello txt world\n")
        (root / "readme.md").write_text("# Hello\n\nmarkdown content\n")
        yield root


def test_parse_txt(corpus):
    assert parse_document(corpus / "note.txt") == "hello txt world\n"


def test_parse_md(corpus):
    text = parse_document(corpus / "readme.md")
    assert "markdown content" in text


def test_parse_pdf_round_trip(tmp_path):
    pdf_path = tmp_path / "paper.pdf"
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(str(pdf_path))
    text = parse_document(pdf_path)
    assert isinstance(text, str)


def test_parse_corrupt_raises_no_crash(tmp_path):
    corrupt = tmp_path / "broken.pdf"
    corrupt.write_bytes(b"%PDF-1.4 not a real pdf garbage content here")
    with pytest.raises(DocumentParseError):
        parse_document(corrupt)


def test_parse_unsupported_raises(tmp_path):
    unsupported = tmp_path / "data.xyz"
    unsupported.write_text("some data")
    with pytest.raises(DocumentParseError):
        parse_document(unsupported)


def test_markdown_cleanup_and_front_matter(tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text(
        "---\n"
        "title: Secret Title\n"
        "author: Teja\n"
        "---\n"
        "# Heading One { #heading-one }\n\n"
        "Some **bold** and _italic_ text with [a link](https://example.com) "
        "and `__init__.py`.\n\n"
        "```python\n"
        "def __init__(self):\n"
        '    return "**keep me**"\n'
        "```\n",
        encoding="utf-8",
    )
    text = parse_document(doc)
    assert "Secret Title" not in text
    assert "author: Teja" not in text
    assert "{#" not in text
    assert "## " not in text
    assert text.startswith("Heading One")
    assert "**bold**" not in text
    assert "_italic_" not in text
    assert "](https://example.com)" not in text
    assert "a link" in text
    assert "__init__.py" in text
    assert "def __init__(self):" in text
    assert 'return "**keep me**"' in text


def test_offsets_match_cleaned_markdown(tmp_path):
    from app.services.chunker import ChunkConfig, chunk_document

    doc = tmp_path / "doc.md"
    doc.write_text(
        "intro text here.\n\n## Section { #sec }\n\n" + ("A sentence with **bold** words. " * 40),
        encoding="utf-8",
    )
    parsed = parse_document(doc)
    for parent in chunk_document(parsed, ChunkConfig()):
        assert parent.content == parsed[parent.char_start : parent.char_end]
        for child in parent.children:
            assert child.content == parsed[child.char_start : child.char_end]


def test_pdf_front_matter_skipped():
    raw = "Paper Title\nAuthor One, Author Two\nauthor@example.com\nAbstract\nBody text here.\n"
    cleaned = _strip_pdf_front_matter(raw)
    assert cleaned.startswith("Abstract")
    assert "Paper Title" not in cleaned
    assert "Author One" not in cleaned
    assert "Body text here." in cleaned
    assert _strip_pdf_front_matter("No front matter here.") == "No front matter here."
