"""The short history of role categories: who added, edited, deleted or restored one, and what it
was before. Summaries are plain words with the names of categories, never email addresses."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.activity.models import ActivityLog
from app.modules.auth.models import User
from app.modules.usage.context import current_user_id

ENTITY_ROLE_CATEGORY = "role_category"

ACTION_CREATED = "created"
ACTION_UPDATED = "updated"
ACTION_DELETED = "deleted"
ACTION_RESTORED = "restored"

# What is compared when a category is edited, and how a change to it is put in words.
_FIELDS = ("name", "description", "is_active", "framing_style")


def category_snapshot(category: Any) -> dict[str, Any]:
    return {
        "name": category.name,
        "description": category.description,
        "is_active": bool(category.is_active),
        "framing_style": category.framing_style,
        "is_primary_target": bool(category.is_primary_target),
    }


def _describe_field(field: str, old: Any, new: Any) -> str:
    if field == "name":
        return f'renamed from "{old}"'
    if field == "is_active":
        return "switched on" if new else "switched off"
    if field == "framing_style":
        return f"framing set to {new}"
    return "description cleared" if not new else "description changed"


def describe_edit(before: dict[str, Any], after: dict[str, Any]) -> str | None:
    """ "Edited "Marketing": description changed, switched off", or None when nothing that matters
    changed (so an edit that saved the same values is not logged)."""
    changes = [
        _describe_field(field, before.get(field), after.get(field))
        for field in _FIELDS
        if before.get(field) != after.get(field)
    ]
    if not changes:
        return None
    return f'Edited "{after["name"]}": {", ".join(changes)}'


async def record(
    session: AsyncSession,
    organization_id: uuid.UUID,
    entity_id: uuid.UUID,
    action: str,
    summary: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    entity_type: str = ENTITY_ROLE_CATEGORY,
    user_id: uuid.UUID | None = None,
) -> ActivityLog:
    """Adds one row to the history. `user_id` defaults to whoever is signed in on this request; a
    change made by the system itself (a starter default) passes none and there is none."""
    entry = ActivityLog(
        organization_id=organization_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        summary=summary[:400],
        before=before,
        after=after,
        user_id=user_id if user_id is not None else current_user_id(),
    )
    session.add(entry)
    await session.flush()
    return entry


async def list_history(
    session: AsyncSession,
    organization_id: uuid.UUID,
    entity_type: str = ENTITY_ROLE_CATEGORY,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[tuple[ActivityLog, str | None]], int]:
    """Newest first, each with the display name of the person (or None for the system)."""
    where = (
        ActivityLog.organization_id == organization_id,
        ActivityLog.entity_type == entity_type,
    )
    total = (await session.execute(select(func.count()).where(*where))).scalar_one()
    rows = (
        await session.execute(
            select(ActivityLog, User.display_name)
            .outerjoin(User, User.id == ActivityLog.user_id)
            .where(*where)
            .order_by(ActivityLog.created_at.desc(), ActivityLog.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return [(entry, name) for entry, name in rows], total


async def restorable_entries(
    session: AsyncSession,
    organization_id: uuid.UUID,
    rows: list[tuple[ActivityLog, str | None]],
) -> set[uuid.UUID]:
    """Of these history entries, the ids of the deletions that can be undone: the newest deletion
    of a category that does not exist now. (An older deletion of one that was since put back and
    deleted again is not offered, and neither is one that is already back.)"""
    from app.modules.role_relevance.models import RoleCategory

    deleted = [e for e, _ in rows if e.action == ACTION_DELETED and e.before]
    if not deleted:
        return set()
    entity_ids = {e.entity_id for e in deleted}
    existing = set(
        (
            await session.execute(
                select(RoleCategory.id).where(
                    RoleCategory.organization_id == organization_id,
                    RoleCategory.id.in_(entity_ids),
                )
            )
        ).scalars()
    )
    newest_rows = (
        await session.execute(
            select(ActivityLog.entity_id, func.max(ActivityLog.created_at))
            .where(
                ActivityLog.organization_id == organization_id,
                ActivityLog.action == ACTION_DELETED,
                ActivityLog.entity_id.in_(entity_ids),
            )
            .group_by(ActivityLog.entity_id)
        )
    ).all()
    newest: dict[uuid.UUID, datetime] = {row[0]: row[1] for row in newest_rows}
    return {
        e.id
        for e in deleted
        if e.entity_id not in existing and newest.get(e.entity_id) == e.created_at
    }


async def get_entry(
    session: AsyncSession, organization_id: uuid.UUID, entry_id: uuid.UUID
) -> ActivityLog | None:
    entry = await session.get(ActivityLog, entry_id)
    if entry is None or entry.organization_id != organization_id:
        return None
    return entry
