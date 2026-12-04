from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

ASYNC_DRIVER = "postgresql+asyncpg"
# libpq-only query params that asyncpg rejects as unknown keyword arguments.
INCOMPATIBLE_QUERY_PARAMS = ("sslmode", "channel_binding")
# sslmode values that do not force an encrypted connection.
NON_SSL_MODES = {"disable", "allow", "prefer"}


def sanitize_database_url(raw_url: str) -> tuple[URL, dict[str, Any]]:
    """Adapt a libpq-style PostgreSQL URL (as issued by Neon) to asyncpg.

    Returns the cleaned URL and the ``connect_args`` for ``create_async_engine``.
    """
    url = make_url(raw_url.strip())

    if url.drivername in ("postgresql", "postgres"):
        url = url.set(drivername=ASYNC_DRIVER)

    sslmode = url.query.get("sslmode")
    if isinstance(sslmode, (list, tuple)):
        sslmode = sslmode[-1]

    host = url.host or ""
    is_neon = host.endswith(".neon.tech")
    requires_ssl = (
        sslmode.lower() not in NON_SSL_MODES if sslmode else is_neon
    )

    url = url.difference_update_query(INCOMPATIBLE_QUERY_PARAMS)

    connect_args: dict[str, Any] = {}
    if requires_ssl:
        connect_args["ssl"] = "require"
    if "-pooler" in host:
        # Neon's pooled endpoint runs PgBouncer in transaction mode, which
        # breaks asyncpg's per-connection prepared statement cache.
        connect_args["statement_cache_size"] = 0

    return url, connect_args


class Base(DeclarativeBase):
    pass


_database_url, _connect_args = sanitize_database_url(settings.DATABASE_URL)

engine = create_async_engine(
    _database_url,
    pool_pre_ping=True,
    pool_recycle=300,
    connect_args=_connect_args,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency that yields a request-scoped async session."""
    async with AsyncSessionLocal() as session:
        yield session
