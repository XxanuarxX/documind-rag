"""Initialize the database: enable pgvector and create all tables.

Usage (from the backend/ directory):
    python scripts/init_db.py
"""

import asyncio
import sys
from pathlib import Path

# Make the `app` package importable when running this file directly.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import text  # noqa: E402

from app.core.database import Base, engine  # noqa: E402
from app.models import Document, DocumentChunk  # noqa: E402, F401  (register tables)


async def init_db() -> None:
    try:
        async with engine.begin() as conn:
            version = (await conn.execute(text("SELECT version()"))).scalar_one()
            print(f"[OK] Conexion establecida: {version.split(',')[0]}")

            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
            ext_version = (
                await conn.execute(
                    text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                )
            ).scalar_one()
            print(f"[OK] Extension 'vector' habilitada (v{ext_version})")

            await conn.run_sync(Base.metadata.create_all)
            tables = ", ".join(Base.metadata.tables.keys())
            print(f"[OK] Tablas creadas/verificadas: {tables}")
    finally:
        await engine.dispose()


def main() -> int:
    try:
        asyncio.run(init_db())
    except Exception as exc:  # noqa: BLE001 - surface any failure clearly
        print(f"[ERROR] No se pudo inicializar la base de datos: {type(exc).__name__}: {exc}")
        print("        Revisa DATABASE_URL en backend/.env")
        return 1
    print("[OK] Base de datos lista.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
