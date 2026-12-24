"""Tests for document text extraction (Session 2B)."""
import tempfile
from pathlib import Path

import pypdf
import pytest
from app.services.document_parser import DocumentParseError, parse_document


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
