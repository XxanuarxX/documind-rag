"""Structure-aware chunking with overlap.

Chunks never cross a block boundary (a PDF page or a Markdown section), so each
chunk has exactly one ``page_number`` and one ``section_title`` to cite.
"""

import re
from dataclasses import dataclass

from app.services.parser import ParsedBlock

# Preferred split points, best first.
_BREAKS = ("\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " ")
_EXTRA_BLANK_LINES_RE = re.compile(r"\n{3,}")
_TRAILING_SPACES_RE = re.compile(r"[ \t]+\n")


@dataclass(frozen=True)
class Chunk:
    chunk_index: int
    content: str
    page_number: int
    section_title: str | None


def _normalize(text: str) -> str:
    text = _TRAILING_SPACES_RE.sub("\n", text)
    return _EXTRA_BLANK_LINES_RE.sub("\n\n", text).strip()


def _find_break(text: str, start: int, hard_end: int) -> int:
    """Best split position in the second half of the window ``[start, hard_end)``."""
    floor = start + (hard_end - start) // 2
    for separator in _BREAKS:
        position = text.rfind(separator, floor, hard_end)
        if position != -1:
            return position + len(separator)
    return hard_end


def split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split ``text`` into pieces of at most ``chunk_size`` characters.

    Consecutive pieces share roughly ``overlap`` characters, aligned to a word
    boundary so that no piece starts in the middle of a word.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap * 2 >= chunk_size:
        raise ValueError("overlap must be >= 0 and smaller than half of chunk_size")

    text = _normalize(text)
    if not text:
        return []

    pieces: list[str] = []
    start, length = 0, len(text)
    while start < length:
        hard_end = min(start + chunk_size, length)
        end = hard_end if hard_end == length else _find_break(text, start, hard_end)
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= length:
            break

        next_start = end - overlap
        if overlap and not text[next_start - 1].isspace():
            # Landed mid-word: move forward to the next word start.
            while next_start < end and not text[next_start].isspace():
                next_start += 1
        while next_start < end and text[next_start].isspace():
            next_start += 1
        # `end` is always past the window midpoint and overlap < chunk_size / 2,
        # so this always moves forward.
        start = max(next_start, start + 1)

    return pieces


def chunk_blocks(
    blocks: list[ParsedBlock], chunk_size: int = 1000, overlap: int = 150
) -> list[Chunk]:
    """Chunk every block, numbering chunks consecutively across the document."""
    chunks: list[Chunk] = []
    for block in blocks:
        for piece in split_text(block.text, chunk_size, overlap):
            chunks.append(
                Chunk(
                    chunk_index=len(chunks),
                    content=piece,
                    page_number=block.page_number,
                    section_title=block.section_title,
                )
            )
    return chunks
