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
from html.parser import HTMLParser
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


_SKIP_TAGS = frozenset({
    "script", "style", "noscript", "template", "head", "title",
    "nav", "header", "footer", "aside", "svg", "canvas", "iframe",
    "form", "button", "select", "option", "textarea", "input",
})
_VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})
_HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
_BLOCK_TAGS = frozenset({
    "address", "article", "blockquote", "dd", "div", "dl", "dt",
    "figcaption", "figure", "main", "p", "section", "table", "td",
    "th", "tr",
})
_NOISE_ROLES = frozenset({"navigation", "banner", "contentinfo", "search", "dialog"})
_NOISE_CLASS_TOKENS = frozenset({
    "navheader", "navfooter", "navbar", "sidenav", "breadcrumb",
})
_WHITESPACE = re.compile(r"\s+")


class _ContentRootDetector(HTMLParser):
    """Detect a preferred content root element in an HTML document."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root_mode: str | None = None

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag == "main":
            self.root_mode = "main"
        elif self.root_mode is None:
            attr_map = {key.lower(): (value or "") for key, value in attrs}
            if attr_map.get("id") == "docContent":
                self.root_mode = "docContent"


def _is_html_noise(tag: str, attrs) -> bool:
    if (
        tag in _SKIP_TAGS
        or tag.endswith(("-header", "-footer", "-nav"))
        or tag in {"devsite-toc", "devsite-breadcrumb"}
    ):
        return True
    attr_map = {key.lower(): (value or "") for key, value in attrs}
    if "hidden" in attr_map or attr_map.get("aria-hidden", "").lower() == "true":
        return True
    if attr_map.get("role", "").lower() in _NOISE_ROLES:
        return True
    for key in ("class", "id"):
        tokens = re.split(r"[\s_-]+", attr_map.get(key, "").lower())
        if any(token in _NOISE_CLASS_TOKENS for token in tokens):
            return True
    return False


class _HTMLTextExtractor(HTMLParser):
    """Extract readable text from HTML with block structure preserved."""

    def __init__(self, root_mode: str | None) -> None:
        super().__init__(convert_charrefs=True)
        self.root_mode = root_mode
        self.parts: list[str] = []
        self._skip_depth = 0
        self._root_tag = ""
        self._root_depth = 0
        self._root_done = False
        self._pre_depth = 0
        self._pending_space = False

    def _in_target(self) -> bool:
        return self.root_mode is None or self._root_depth > 0

    def _is_root_start(self, tag: str, attrs) -> bool:
        if self.root_mode == "main":
            return tag == "main"
        if self.root_mode == "docContent":
            attr_map = {key.lower(): (value or "") for key, value in attrs}
            return attr_map.get("id") == "docContent"
        return False

    def _newline(self, count: int = 1) -> None:
        if not self._in_target() or self._skip_depth:
            return
        self.parts.append("\n" * count)
        self._pending_space = False

    def _append_text(self, content: str) -> None:
        last = self.parts[-1] if self.parts else ""
        if self._pending_space and last and not last.endswith(("\n", " ")):
            self.parts.append(" ")
        self.parts.append(content)

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in _VOID_TAGS:
            if not self._in_target() or self._skip_depth:
                return
            if tag == "br":
                if self._pre_depth > 0:
                    self.parts.append("\n")
                else:
                    self._newline()
            elif tag == "hr":
                self._newline(2)
            return
        if self._skip_depth > 0:
            self._skip_depth += 1
            return
        if _is_html_noise(tag, attrs):
            self._skip_depth = 1
            return
        if self.root_mode is not None:
            if self._root_depth > 0:
                if tag == self._root_tag:
                    self._root_depth += 1
            elif not self._root_done and self._is_root_start(tag, attrs):
                self._root_tag = tag
                self._root_depth = 1
            else:
                return
        if not self._in_target():
            return
        if tag in _HEADING_TAGS:
            self._newline(2)
        elif tag in ("ul", "ol"):
            self._newline()
        elif tag == "li":
            self._newline()
            self.parts.append("- ")
            self._pending_space = False
        elif tag == "pre":
            self._newline(2)
            self._pre_depth += 1
        elif tag in _BLOCK_TAGS:
            self._newline()

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in _VOID_TAGS:
            return
        if self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if self.root_mode is not None and self._root_depth == 0:
            return
        if not self._in_target():
            return
        if tag == self._root_tag and self.root_mode is not None:
            self._newline(2)
            self._root_depth = max(0, self._root_depth - 1)
            if self._root_depth == 0:
                self._root_done = True
            return
        if tag in _HEADING_TAGS:
            self._newline(2)
        elif tag in ("ul", "ol", "li"):
            self._newline()
        elif tag == "pre":
            self._pre_depth = max(0, self._pre_depth - 1)
            self._newline(2)
        elif tag in _BLOCK_TAGS:
            self._newline()

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0 or not self._in_target():
            return
        if self._pre_depth > 0:
            self.parts.append(data.replace("\xa0", " "))
            self._pending_space = False
            return
        text = _WHITESPACE.sub(" ", data)
        if not text.strip():
            if text and self.parts:
                self._pending_space = True
            return
        leading = text.startswith(" ")
        trailing = text.endswith(" ")
        content = text.strip()
        if leading or self._pending_space:
            last = self.parts[-1] if self.parts else ""
            if last and not last.endswith(("\n", " ")):
                self.parts.append(" ")
        self._pending_space = False
        self._append_text(content)
        self._pending_space = trailing

    def get_text(self) -> str:
        text = "".join(self.parts).replace("\xa0", " ")
        text = re.sub(r"[ \t]+\n", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()


def _html_to_text(raw_html: str) -> str:
    """Convert HTML to readable text, preferring main content when present."""
    detector = _ContentRootDetector()
    detector.feed(raw_html)
    detector.close()
    extractor = _HTMLTextExtractor(root_mode=detector.root_mode)
    extractor.feed(raw_html)
    extractor.close()
    return extractor.get_text()


def parse_document(file_path: Path) -> str:
    """Extract text from a .md, .txt, .pdf, or .html/.htm file.

    Raises DocumentParseError for corrupt, unreadable, or unsupported files.
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    try:
        if suffix in {".md", ".markdown"}:
            return _clean_markdown(path.read_text(encoding="utf-8"))
        if suffix == ".txt":
            return path.read_text(encoding="utf-8")
        if suffix in {".html", ".htm"}:
            return _html_to_text(path.read_text(encoding="utf-8", errors="replace"))
        if suffix == ".pdf":
            reader = pypdf.PdfReader(str(path))
            parts = [page.extract_text() or "" for page in reader.pages]
            return _strip_pdf_front_matter("\n".join(parts))
        raise DocumentParseError(f"Unsupported file type: {suffix}")
    except DocumentParseError:
        raise
    except Exception as exc:  # corrupt / unreadable -> controlled error, no crash
        raise DocumentParseError(f"Failed to parse {path}: {exc}") from exc
