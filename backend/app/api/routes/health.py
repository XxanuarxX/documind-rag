from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    try:
        await db.execute(text("SELECT 1"))
        pgvector_enabled = (
            await db.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
            )
        ).scalar_one_or_none() is not None
    except Exception as exc:  # noqa: BLE001 - any DB failure means unhealthy
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "database": "disconnected",
                "pgvector_enabled": False,
                "ai_mode": settings.ai_mode,
                "detail": f"Database connection failed: {type(exc).__name__}: {exc}",
            },
        )

    if not pgvector_enabled:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "database": "connected",
                "pgvector_enabled": False,
                "ai_mode": settings.ai_mode,
                "detail": "pgvector extension is not enabled. Run: python scripts/init_db.py",
            },
        )

    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "database": "connected",
            "pgvector_enabled": True,
            "ai_mode": settings.ai_mode,
        },
    )
