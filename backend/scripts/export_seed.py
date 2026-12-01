"""Writes a starter-data pack from a database, so what a team has curated can ship with the app.

    python scripts/export_seed.py                      # from DATABASE_URL (the local database)
    python scripts/export_seed.py --database-url <url> # from another one, e.g. a copy of live data

It reads only; nothing in the database changes. Today the one pack is the role categories (name,
description, which are primary, which are active, the writing style). A pack file is never edited
once it has been applied anywhere: new content is a new version (`--version 2`), and the file name
carries the version. The script refuses to overwrite an existing version unless told to.
Offerings are deliberately not exported: the worker reads the website and a person approves.
"""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import get_settings  # noqa: E402
from app.core.tenancy import DEFAULT_ORGANIZATION_ID  # noqa: E402
from app.modules.role_relevance.models import RoleCategory  # noqa: E402
from app.modules.seed.loader import DATA_DIR  # noqa: E402


async def _export(url: str, version: int, force: bool) -> Path:
    target = DATA_DIR / f"role_categories.v{version}.json"
    if target.exists() and not force:
        raise SystemExit(
            f"{target.name} already exists; use --version {version + 1} for new content"
        )
    engine = create_async_engine(url)
    try:
        async with async_sessionmaker(engine)() as session:
            categories = (
                (
                    await session.execute(
                        select(RoleCategory)
                        .where(RoleCategory.organization_id == DEFAULT_ORGANIZATION_ID)
                        .order_by(RoleCategory.name)
                    )
                )
                .scalars()
                .all()
            )
    finally:
        await engine.dispose()
    rows = [
        {
            "name": c.name,
            "description": c.description,
            "is_primary_target": c.is_primary_target,
            "is_active": c.is_active,
            "framing_style": c.framing_style,
        }
        for c in categories
    ]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(
            {
                "name": "role_categories",
                "version": version,
                "exported_at": datetime.now(UTC).strftime("%Y-%m-%d"),
                "rows": rows,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return target


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--database-url", default=get_settings().database_url)
    parser.add_argument("--version", type=int, default=1)
    parser.add_argument("--force", action="store_true", help="overwrite a pack file that exists")
    args = parser.parse_args()
    path = asyncio.run(_export(args.database_url, args.version, args.force))
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
