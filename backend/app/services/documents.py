"""Document ingestion pipeline and CRUD operations."""

import asyncio
import uuid
from pathlib import PurePath

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.core.config import settings
from app.core.errors import (
    DocumentNotFoundError,
    EmptyDocumentError,
    FileTooLargeError,
    UnsupportedFileTypeError,
)
from app.models import Document, DocumentChunk
from app.services import embeddings
from app.services.chunker import Chunk, chunk_blocks
from app.services.parser import ParsedDocument, get_extension, parse_document

# Extensions accepted by the upload endpoint (the parser itself also reads .txt).
UPLOAD_EXTENSIONS = {".pdf", ".md"}


def _parse_and_chunk(filename: str, data: bytes) -> tuple[ParsedDocument, list[Chunk]]:
    parsed = parse_document(filename, data)
    chunks = chunk_blocks(parsed.blocks, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP)
    if not chunks:
        raise EmptyDocumentError(f"File '{filename}' has no text content.")
    return parsed, chunks


async def ingest_document(db: AsyncSession, filename: str, data: bytes) -> Document:
    """Parse, chunk, embed and persist an uploaded file."""
    filename = PurePath(filename or "").name
    extension = get_extension(filename)
    if extension not in UPLOAD_EXTENSIONS:
        raise UnsupportedFileTypeError(
            f"Unsupported file type '{extension or filename}'. "
            f"Allowed: {', '.join(sorted(UPLOAD_EXTENSIONS))}"
        )
    if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise FileTooLargeError(
            f"File '{filename}' exceeds the {settings.MAX_UPLOAD_MB} MB limit."
        )

    # PDF parsing is CPU-bound and synchronous: keep it off the event loop.
    parsed, chunks = await asyncio.to_thread(_parse_and_chunk, filename, data)
    vectors = await embeddings.embed_texts([chunk.content for chunk in chunks])

    document = Document(
        filename=filename[:255],
        file_type=parsed.file_type,
        title=parsed.title[:255],
        total_pages=parsed.total_pages,
        chunk_count=len(chunks),
        chunks=[
            DocumentChunk(
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                section_title=chunk.section_title[:255] if chunk.section_title else None,
                content=chunk.content,
                embedding=vector,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ],
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)
    return document


async def list_documents(db: AsyncSession) -> list[Document]:
    result = await db.execute(select(Document).order_by(Document.created_at.desc()))
    return list(result.scalars().all())


async def count_documents(db: AsyncSession) -> int:
    return (await db.execute(select(func.count()).select_from(Document))).scalar_one()


async def get_document(db: AsyncSession, document_id: uuid.UUID) -> Document:
    document = await db.get(Document, document_id)
    if document is None:
        raise DocumentNotFoundError(f"Document '{document_id}' not found.")
    return document


async def get_document_chunks(
    db: AsyncSession, document_id: uuid.UUID
) -> list[DocumentChunk]:
    """Chunks in reading order, without loading the 768-float embeddings."""
    result = await db.execute(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .options(defer(DocumentChunk.embedding))
        .order_by(DocumentChunk.chunk_index)
    )
    return list(result.scalars().all())


async def delete_document(db: AsyncSession, document_id: uuid.UUID) -> None:
    document = await get_document(db, document_id)
    # Chunks are removed by the database (ON DELETE CASCADE).
    await db.delete(document)
    await db.commit()
