"""Text extraction for PDF and Markdown/plain-text files.

Every extracted block keeps the metadata needed for exact citations:
the page it came from and the section heading it belongs to.
"""

import re
from dataclasses import dataclass, field
from pathlib import PurePath

import pymupdf

from app.core.errors import (
    CorruptDocumentError,
    EmptyDocumentError,
    UnsupportedFileTypeError,
)

PDF_EXTENSIONS = {".pdf"}
TEXT_EXTENSIONS = {".md", ".markdown", ".txt"}
SUPPORTED_EXTENSIONS = PDF_EXTENSIONS | TEXT_EXTENSIONS

_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")


@dataclass(frozen=True)
class ParsedBlock:
    """A contiguous piece of text that shares one page and one section."""

    text: str
    page_number: int = 1
    section_title: str | None = None


@dataclass
class ParsedDocument:
    title: str
    file_type: str  # "pdf" | "md"
    total_pages: int = 1
    blocks: list[ParsedBlock] = field(default_factory=list)


def get_extension(filename: str) -> str:
    return PurePath(filename).suffix.lower()


def parse_document(filename: str, data: bytes) -> ParsedDocument:
    """Dispatch on file extension. Raises a ``DocuMindError`` subclass on bad input."""
    extension = get_extension(filename)
    if extension not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFileTypeError(
            f"Unsupported file type '{extension or filename}'. "
            f"Allowed: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )
    if not data or not data.strip():
        raise EmptyDocumentError(f"File '{filename}' is empty.")

    if extension in PDF_EXTENSIONS:
        return parse_pdf(filename, data)
    return parse_markdown(filename, data)


def _clean(text: str) -> str:
    # PostgreSQL rejects NUL bytes in text columns.
    return text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")


def _fallback_title(filename: str) -> str:
    return PurePath(filename).stem or filename


# --------------------------------------------------------------------- PDF


def _sections_by_page(toc: list[list], total_pages: int) -> dict[int, str]:
    """Map each page to the last outline (bookmark) entry starting at or before it."""
    starts: dict[int, str] = {}
    for entry in toc:
        title, page = str(entry[1]).strip(), int(entry[2])
        if title and page >= 1:
            starts[page] = title  # the last entry on a page wins
    sections: dict[int, str] = {}
    current: str | None = None
    for page in range(1, total_pages + 1):
        current = starts.get(page, current)
        if current:
            sections[page] = current
    return sections


def parse_pdf(filename: str, data: bytes) -> ParsedDocument:
    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # noqa: BLE001 - pymupdf raises several error types
        raise CorruptDocumentError(
            f"File '{filename}' is not a valid PDF or is corrupted."
        ) from exc

    with pdf:
        if pdf.needs_pass:
            raise CorruptDocumentError(
                f"File '{filename}' is password-protected and cannot be read."
            )
        try:
            total_pages = pdf.page_count
            sections = _sections_by_page(pdf.get_toc(simple=True), total_pages)
            blocks = []
            for index in range(total_pages):
                text = _clean(pdf[index].get_text("text")).strip()
                if text:
                    page_number = index + 1
                    blocks.append(
                        ParsedBlock(
                            text=text,
                            page_number=page_number,
                            section_title=sections.get(page_number),
                        )
                    )
            metadata_title = ((pdf.metadata or {}).get("title") or "").strip()
        except Exception as exc:  # noqa: BLE001
            raise CorruptDocumentError(
                f"File '{filename}' could not be read: it appears to be corrupted."
            ) from exc

    if not blocks:
        raise EmptyDocumentError(
            f"File '{filename}' has no extractable text (it may be a scanned PDF)."
        )

    return ParsedDocument(
        title=_clean(metadata_title) or _fallback_title(filename),
        file_type="pdf",
        total_pages=max(total_pages, 1),
        blocks=blocks,
    )


# ---------------------------------------------------------- Markdown / text


def _decode(filename: str, data: bytes) -> str:
    if b"\x00" in data:
        raise CorruptDocumentError(
            f"File '{filename}' is not a text file (binary content detected)."
        )
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return data.decode("cp1252")
        except UnicodeDecodeError as exc:
            raise CorruptDocumentError(
                f"File '{filename}' is not valid UTF-8 text."
            ) from exc


def parse_markdown(filename: str, data: bytes) -> ParsedDocument:
    """Split Markdown (or plain text) into one block per heading section."""
    text = _clean(_decode(filename, data))

    title: str | None = None
    blocks: list[ParsedBlock] = []
    section: str | None = None
    heading_line: str | None = None
    body: list[str] = []
    in_fence = False

    def flush() -> None:
        content = "\n".join(body).strip()
        if content:
            if heading_line:
                content = f"{heading_line}\n\n{content}"
            blocks.append(ParsedBlock(text=content, page_number=1, section_title=section))
        body.clear()

    for line in text.split("\n"):
        if _FENCE_RE.match(line):
            in_fence = not in_fence
        match = None if in_fence else _HEADING_RE.match(line)
        if match is None:
            body.append(line)
            continue
        flush()
        section = match.group(2).strip()
        heading_line = line.strip()
        if title is None and len(match.group(1)) == 1:
            title = section
    flush()

    if not blocks:
        raise EmptyDocumentError(f"File '{filename}' has no text content.")

    return ParsedDocument(
        title=title or _fallback_title(filename),
        file_type="md",
        total_pages=1,
        blocks=blocks,
    )
