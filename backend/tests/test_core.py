import os

# Settings require DATABASE_URL at import time; no connection is opened here.
os.environ.setdefault(
    "DATABASE_URL", "postgresql://user:pass@ep-test.us-east-1.aws.neon.tech/neondb?sslmode=require"
)

from app.core.config import Settings  # noqa: E402
from app.core.database import sanitize_database_url  # noqa: E402


def test_neon_url_is_adapted_for_asyncpg():
    url, connect_args = sanitize_database_url(
        "postgresql://user:p%40ss@ep-x.us-east-1.aws.neon.tech/neondb"
        "?sslmode=require&channel_binding=require"
    )
    assert url.drivername == "postgresql+asyncpg"
    assert "sslmode" not in url.query
    assert "channel_binding" not in url.query
    assert url.password == "p@ss"
    assert connect_args == {"ssl": "require"}


def test_postgres_prefix_and_no_ssl():
    url, connect_args = sanitize_database_url("postgres://u:p@localhost:5432/db")
    assert url.drivername == "postgresql+asyncpg"
    assert connect_args == {}


def test_sslmode_disable_does_not_force_ssl():
    _, connect_args = sanitize_database_url(
        "postgresql+asyncpg://u:p@localhost/db?sslmode=disable"
    )
    assert connect_args == {}


def test_pooler_host_disables_statement_cache():
    _, connect_args = sanitize_database_url(
        "postgresql://u:p@ep-x-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require"
    )
    assert connect_args == {"ssl": "require", "statement_cache_size": 0}


def test_demo_mode_follows_gemini_key():
    base = {"DATABASE_URL": "postgresql://u:p@localhost/db", "_env_file": None}
    assert Settings(GEMINI_API_KEY=None, **base).is_demo_mode is True
    assert Settings(GEMINI_API_KEY="", **base).is_demo_mode is True
    assert Settings(GEMINI_API_KEY="   ", **base).is_demo_mode is True
    assert Settings(GEMINI_API_KEY="abc", **base).is_demo_mode is False
