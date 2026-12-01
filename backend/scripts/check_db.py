"""One-command database check for a new server. Read-only. Run from the backend folder:
    python scripts/check_db.py
Connects the way the running application does (DATABASE_URL in .env) and prints OK or PROBLEM."""
# ruff: noqa: E402, E501

import asyncio
import os
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_BACKEND))
os.chdir(_BACKEND)  # settings are read from .env in the current folder  # the backend folder, so `app` imports

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings


async def main() -> int:
    engine = create_async_engine(get_settings().database_url)
    try:
        async with engine.connect() as c:
            tables = (await c.execute(text(
                "select count(*) from information_schema.tables where table_schema='public'"))).scalar()
            orgs = (await c.execute(text("select count(*) from organizations"))).scalar()
            vector = (await c.execute(text(
                "select count(*) from pg_extension where extname='vector'"))).scalar()
    except Exception as exc:  # noqa: BLE001 - this is a diagnostic tool
        print(f"PROBLEM: cannot use the database with the DATABASE_URL in .env: {exc}")
        return 1
    finally:
        await engine.dispose()
    print(f"tables={tables} organizations={orgs} pgvector={'yes' if vector else 'no'}")
    if tables >= 40 and orgs == 1 and vector:
        print("OK: the database is set up and the application login works.")
        return 0
    print("PROBLEM: the database is not fully set up. Run setup-database.ps1 again.")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
