"""Read-only: the latest background jobs and what the worker did with them. Run from the backend
folder:  py scripts/check_jobs.py"""
# ruff: noqa: E402, E501

import asyncio
import os
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_BACKEND))
os.chdir(_BACKEND)  # settings are read from .env in the current folder

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings


async def main() -> None:
    engine = create_async_engine(get_settings().database_url)
    async with engine.connect() as c:
        rows = (await c.execute(text(
            "select job_type, status, created_at, started_at, finished_at, "
            "left(coalesce(error,''), 160), progress::text "
            "from jobs order by created_at desc limit 8"))).all()
    await engine.dispose()
    if not rows:
        print("No jobs yet.")
    for r in rows:
        print(f"{r[0]:20} {r[1]:9} created={r[2]:%H:%M:%S} started={r[3] and format(r[3], '%H:%M:%S')} "
              f"finished={r[4] and format(r[4], '%H:%M:%S')} progress={r[6]} error={r[5]}")


asyncio.run(main())
