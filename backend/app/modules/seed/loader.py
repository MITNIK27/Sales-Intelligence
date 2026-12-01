"""Starter data that ships with the application and is loaded once into a new system.

Only things a website cannot tell us belong here: today, the role categories (which job
functions matter to InfoBeans). Offerings are never seeded: the worker reads the website and a
person approves.

A pack is applied once and recorded in `seed_packs`, so something an administrator deletes later is
never put back, and applying again changes nothing. A category that already exists (same name, any
case) is left alone, so what was added by hand on a live system is never duplicated. Nothing here is
needed for the application to work: with no packs, or if loading fails, the system runs and the data
is simply added in the app."""

import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenancy import DEFAULT_ORGANIZATION_ID
from app.modules.activity import service as activity
from app.modules.role_relevance.models import FRAMING_STYLE_BUSINESS
from app.modules.role_relevance.service import category_name_exists, create_category
from app.modules.seed.models import SeedPack

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent / "data"

Apply = Callable[[AsyncSession, uuid.UUID, list[dict[str, Any]]], Awaitable[int]]


async def _apply_role_categories(
    session: AsyncSession, organization_id: uuid.UUID, rows: list[dict[str, Any]]
) -> int:
    added = 0
    for row in rows:
        name = str(row["name"]).strip()
        if not name or await category_name_exists(session, organization_id, name):
            continue
        category = await create_category(
            session,
            organization_id,
            name=name,
            description=row.get("description"),
            is_primary_target=bool(row.get("is_primary_target", False)),
            is_active=bool(row.get("is_active", True)),
            framing_style=row.get("framing_style") or FRAMING_STYLE_BUSINESS,
        )
        await activity.record(
            session,
            organization_id,
            category.id,
            activity.ACTION_CREATED,
            f'Added "{name}" (starter default)',
            after=activity.category_snapshot(category),
            user_id=None,
        )
        added += 1
    return added


@dataclass(frozen=True)
class Pack:
    name: str
    version: int
    file: str
    apply: Apply


# New content is a new version, never an edit of one that has been applied somewhere.
PACKS: tuple[Pack, ...] = (
    Pack("role_categories", 1, "role_categories.v1.json", _apply_role_categories),
)


async def apply_seed_packs(
    session: AsyncSession,
    organization_id: uuid.UUID = DEFAULT_ORGANIZATION_ID,
    directory: Path = DATA_DIR,
    packs: tuple[Pack, ...] = PACKS,
) -> dict[str, int]:
    """Applies every pack this database has not had yet. Returns how many rows each added."""
    applied: dict[str, int] = {}
    try:
        for pack in packs:
            already = (
                await session.execute(
                    select(SeedPack).where(
                        SeedPack.name == pack.name, SeedPack.version == pack.version
                    )
                )
            ).scalar_one_or_none()
            if already is not None:
                continue
            path = directory / pack.file
            if not path.is_file():
                logger.warning("starter data file %s is missing; skipping it", pack.file)
                continue
            rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
            async with session.begin_nested():
                added = await pack.apply(session, organization_id, rows)
                session.add(SeedPack(name=pack.name, version=pack.version, rows_added=added))
            applied[pack.name] = added
        await session.commit()
    except (ProgrammingError, DBAPIError) as exc:
        await session.rollback()
        logger.warning("starter data was not loaded (is the database migrated?): %s", exc)
        return {}
    return applied
