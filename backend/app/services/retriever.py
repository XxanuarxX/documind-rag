"""Vector retrieval: top-k chunks by cosine similarity with pgvector."""

import uuid
from dataclasses import dataclass

from pgvector.sqlalchemy import Vector
from sqlalchemy import Float, bindparam, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.config import settings
from app.models import Document, DocumentChunk
from app.models.document import EMBEDDING_DIM
from app.services import embeddings


@dataclass(frozen=True)
class RetrievedChunk:
    document_id: uuid.UUID
    filename: str
    chunk_index: int
    page_number: int
    section_title: str | None
    content: str
    similarity: float


def _cosine_distance(db: AsyncSession, vector: list[float]) -> ColumnElement[float]:
    if db.get_bind().dialect.name == "postgresql":
        # pgvector operator: embedding <=> :vector
        return DocumentChunk.embedding.cosine_distance(vector)
    # Other dialects (the SQLite test database) must provide an equivalent
    # `cosine_distance(a, b)` SQL function.
    return func.cosine_distance(
        DocumentChunk.embedding,
        bindparam("query_vector", value=vector, type_=Vector(EMBEDDING_DIM)),
        type_=Float,
    )


async def retrieve(
    db: AsyncSession,
    question: str,
    top_k: int = 5,
    document_ids: list[uuid.UUID] | None = None,
) -> list[RetrievedChunk]:
    """Return the ``top_k`` most similar chunks, best first."""
    query_vector = await embeddings.embed_query(question)
    distance = _cosine_distance(db, query_vector).label("distance")

    statement = (
        select(
            DocumentChunk.document_id,
            Document.filename,
            DocumentChunk.chunk_index,
            DocumentChunk.page_number,
            DocumentChunk.section_title,
            DocumentChunk.content,
            distance,
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        # Secondary keys make the order deterministic when distances tie.
        .order_by(distance, Document.filename, DocumentChunk.chunk_index)
        .limit(top_k)
    )
    if document_ids:
        statement = statement.where(DocumentChunk.document_id.in_(document_ids))

    rows = (await db.execute(statement)).all()
    chunks = [
        RetrievedChunk(
            document_id=row.document_id,
            filename=row.filename,
            chunk_index=row.chunk_index,
            page_number=row.page_number,
            section_title=row.section_title,
            content=row.content,
            similarity=round(max(-1.0, min(1.0, 1.0 - float(row.distance))), 4),
        )
        for row in rows
    ]

    if settings.MIN_SIMILARITY > 0:
        chunks = [c for c in chunks if c.similarity >= settings.MIN_SIMILARITY]
    if settings.is_demo_mode:
        # Demo vectors are lexical, and hash collisions give unrelated chunks a
        # small random similarity. Keep only chunks that really share a
        # meaningful word with the question.
        question_tokens = embeddings.content_tokens(question)
        chunks = [
            c for c in chunks if question_tokens & embeddings.content_tokens(c.content)
        ]
    return chunks
