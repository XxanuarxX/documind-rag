import os

# Must run before any `app` import: tests never touch the real database in
# backend/.env and always run in demo mode (environment beats the .env file).
os.environ["DATABASE_URL"] = "postgresql://user:pass@127.0.0.1:1/test_db"
os.environ["GEMINI_API_KEY"] = ""

import json  # noqa: E402

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import event  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.core.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


def _cosine_distance(a: str, b: str) -> float:
    """Same result as pgvector's `a <=> b` for vectors stored as '[x,y,...]' text."""
    va, vb = np.array(json.loads(a)), np.array(json.loads(b))
    return 1.0 - float(va @ vb) / float(np.linalg.norm(va) * np.linalg.norm(vb))


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def session_factory():
    """In-memory SQLite database with the real schema, isolated per test."""
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record):
        # SQLite only honours ON DELETE CASCADE when this pragma is on.
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
        # Stand-in for pgvector's `<=>` operator (see services/retriever.py).
        dbapi_connection.create_function("cosine_distance", 2, _cosine_distance)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def client(session_factory):
    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()
