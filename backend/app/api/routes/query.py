from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.query import QueryRequest, QueryResponse
from app.services import rag

router = APIRouter(tags=["query"])


@router.post("/query", response_model=QueryResponse)
async def query_documents(
    request: QueryRequest, db: AsyncSession = Depends(get_db)
) -> QueryResponse:
    return await rag.answer_question(
        db, request.question, request.top_k, request.document_ids
    )
