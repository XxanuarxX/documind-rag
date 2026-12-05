import uuid
from datetime import datetime
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class ChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    chunk_index: int = Field(ge=0)
    content: str = Field(min_length=1)
    section_title: str | None = None
    page_number: int = Field(ge=1)


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: uuid.UUID
    filename: str
    file_type: Literal["pdf", "md"]
    title: str
    # Ingestion is synchronous: a stored document is always fully indexed.
    status: Literal["indexed"] = "indexed"
    total_pages: int = Field(ge=1)
    # Stored as `chunk_count` on the ORM model.
    total_chunks: int = Field(
        ge=0, validation_alias=AliasChoices("total_chunks", "chunk_count")
    )
    created_at: datetime


class DocumentListResponse(BaseModel):
    documents: list[DocumentResponse]
    total: int = Field(ge=0)


class DocumentDetailResponse(DocumentResponse):
    chunks: list[ChunkResponse]
