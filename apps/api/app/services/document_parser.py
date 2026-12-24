"""Document text extraction for .md, .txt, and .pdf (Session 2B).

Parsing never crashes the caller: corrupt or unsupported files raise
:class:`DocumentParseError`, a controlled error the ingestion loop can record
and move past instead of failing the whole batch.
"""
from pathlib import Path

import pypdf


class DocumentParseError(Exception):
    """Raised when a document cannot be parsed."""


def parse_document(file_path: Path) -> str:
    """Extract text from a .md, .txt, or .pdf file.

    Raises DocumentParseError for corrupt, unreadable, or unsupported files.
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    try:
        if suffix in {".md", ".markdown", ".txt"}:
            return path.read_text(encoding="utf-8")
        if suffix == ".pdf":
            reader = pypdf.PdfReader(str(path))
            parts = [page.extract_text() or "" for page in reader.pages]
            return "\n".join(parts)
        raise DocumentParseError(f"Unsupported file type: {suffix}")
    except DocumentParseError:
        raise
    except Exception as exc:  # corrupt / unreadable -> controlled error, no crash
        raise DocumentParseError(f"Failed to parse {path}: {exc}") from exc
