"""Document text extraction for .md, .txt, and .pdf (Session 2B).

Parsing never crashes the caller: corrupt or unsupported files raise
:class:`DocumentParseError`, a controlled error the ingestion loop can record
and move past instead of failing the whole batch.

Markdown is cleaned before chunking (anchors, heading markers, link/emphasis
syntax, YAML front-matter removed; code blocks preserved). PDF title/author
front-matter before an Abstract heading is skipped.
"""
from __future__ import annotations

import re
from pathlib import Path

import pypdf


class DocumentParseError(Exception):
    """Raised when a document cannot be parsed."""


_ANCHOR = re.compile(r"\s*\{\s*#[^}]*\}")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+")
_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_REF_LINK = re.compile(r"\[([^\]]+)\]\[[^\]]*\]")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_UNDER_BOLD = re.compile(r"(?<!\w)__(?!\s)(.+?)(?<!\s)__(?!\w)")
_ITALIC = re.compile(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)")
_UNDER_ITALIC = re.compile(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)")
_INLINE_CODE = re.compile(r"`([^`]+)`")
_FENCE = re.compile(r"^\s*(```|~~~)")
_DIRECTIVE = re.compile(r"^\s*///.*$")
_CODE_TOKEN = re.compile(r"\x00CODE(\d+)\x00")


def _strip_front_matter(text: str) -> str:
    """Remove leading YAML front-matter (--- ... ---) if present."""
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return text
    for i in range(1, len(lines)):
        if lines[i].strip() in {"---", "..."}:
            return "".join(lines[i + 1 :])
    return text


def _clean_line(line: str) -> str:
    code_spans: list[str] = []

    def stash_code(match: re.Match[str]) -> str:
        code_spans.append(match.group(1))
        return f"\x00CODE{len(code_spans) - 1}\x00"

    line = _INLINE_CODE.sub(stash_code, line)
    line = _ANCHOR.sub("", line)
    line = _HEADING.sub("", line)
    line = _IMAGE.sub(r"\1", line)
    for _ in range(2):
        line = _LINK.sub(r"\1", line)
    line = _REF_LINK.sub(r"\1", line)
    line = _BOLD.sub(r"\1", line)
    line = _UNDER_BOLD.sub(r"\1", line)
    line = _ITALIC.sub(r"\1", line)
    line = _UNDER_ITALIC.sub(r"\1", line)
    line = _CODE_TOKEN.sub(lambda m: code_spans[int(m.group(1))], line)
    return line.rstrip()


def _clean_markdown(text: str) -> str:
    """Strip common markdown markup while keeping code blocks readable."""
    text = _strip_front_matter(text)
    out: list[str] = []
    in_code = False
    for line in text.splitlines():
        if _FENCE.match(line):
            in_code = not in_code
            continue
        if in_code:
            out.append(line.rstrip())
        elif _DIRECTIVE.match(line):
            continue
        else:
            out.append(_clean_line(line))
    cleaned = "\n".join(out)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _strip_pdf_front_matter(text: str) -> str:
    """Skip a leading title/author block that appears before an Abstract heading."""
    lines = text.splitlines(keepends=True)
    offset = 0
    for line in lines:
        if offset > 1500:
            break
        if re.match(r"^\s*abstract\b", line, flags=re.IGNORECASE):
            return text[offset:] if offset > 0 else text
        offset += len(line)
    return text


def parse_document(file_path: Path) -> str:
    """Extract text from a .md, .txt, or .pdf file.

    Raises DocumentParseError for corrupt, unreadable, or unsupported files.
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    try:
        if suffix in {".md", ".markdown"}:
            return _clean_markdown(path.read_text(encoding="utf-8"))
        if suffix == ".txt":
            return path.read_text(encoding="utf-8")
        if suffix == ".pdf":
            reader = pypdf.PdfReader(str(path))
            parts = [page.extract_text() or "" for page in reader.pages]
            return _strip_pdf_front_matter("\n".join(parts))
        raise DocumentParseError(f"Unsupported file type: {suffix}")
    except DocumentParseError:
        raise
    except Exception as exc:  # corrupt / unreadable -> controlled error, no crash
        raise DocumentParseError(f"Failed to parse {path}: {exc}") from exc
