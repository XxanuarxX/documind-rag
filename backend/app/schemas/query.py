import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

Question = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class QueryRequest(BaseModel):
    question: Question
    top_k: int = Field(default=5, ge=1, le=15)
    # Restrict the search to these documents; None or [] searches everything.
    document_ids: list[uuid.UUID] | None = None


class Citation(BaseModel):
    document_id: uuid.UUID
    filename: str
    section_title: str | None = None
    page_number: int = Field(ge=1)
    chunk_index: int = Field(ge=0)
    excerpt: str
    similarity_score: float


class QueryResponse(BaseModel):
    answer: str
    # citations[n - 1] is the source referenced as "[n]" in the answer.
    citations: list[Citation]
    ai_mode: Literal["demo", "gemini"]
    chunks_retrieved: int = Field(ge=0)
