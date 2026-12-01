import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.tenancy import DEFAULT_ORGANIZATION_ID
from app.db.session import get_db
from app.modules.activity import service as activity
from app.modules.ai_recommendation.gemini_client import GeminiClientError
from app.modules.auth.deps import require
from app.modules.auth.permissions import Action
from app.modules.role_relevance.role_relevance_generator import GeminiRoleRelevanceGenerator
from app.modules.role_relevance.schemas import (
    RoleCategoryCreate,
    RoleCategoryHistoryItem,
    RoleCategoryHistoryList,
    RoleCategoryList,
    RoleCategoryOut,
    RoleCategoryUpdate,
    RoleRelevanceResultOut,
)
from app.modules.role_relevance.service import (
    CompanyNeedsReviewError,
    CompanyNotFoundError,
    NoCategoriesConfiguredError,
    NoContactsError,
    category_name_exists,
    create_category,
    delete_category,
    get_category,
    list_categories,
    list_latest_role_relevance,
    restore_category,
    run_role_relevance_check,
    update_category,
)

category_router = APIRouter(prefix="/role-categories", tags=["role-relevance"])

# Mounted under the companies prefix for locality — same reasoning as api/v1/qualification.py's
# company_router.
company_router = APIRouter(prefix="/companies", tags=["role-relevance"])


@category_router.post(
    "",
    response_model=RoleCategoryOut,
    status_code=201,
    dependencies=[Depends(require(Action.ROLE_CATEGORIES_MANAGE))],
)
async def create_category_endpoint(
    body: RoleCategoryCreate, session: AsyncSession = Depends(get_db)
) -> RoleCategoryOut:
    category = await create_category(
        session,
        DEFAULT_ORGANIZATION_ID,
        name=body.name,
        description=body.description,
        is_active=body.is_active,
        framing_style=body.framing_style,
    )
    await activity.record(
        session,
        DEFAULT_ORGANIZATION_ID,
        category.id,
        activity.ACTION_CREATED,
        f'Added "{category.name}"',
        after=activity.category_snapshot(category),
    )
    await session.commit()
    return RoleCategoryOut.model_validate(category)


@category_router.get("", response_model=RoleCategoryList)
async def list_categories_endpoint(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> RoleCategoryList:
    categories, total = await list_categories(session, DEFAULT_ORGANIZATION_ID, limit, offset)
    items = [RoleCategoryOut.model_validate(c) for c in categories]
    return RoleCategoryList(items=items, total=total, limit=limit, offset=offset)


# The history routes come before "/{category_id}": otherwise "history" would be read as an id.
@category_router.get(
    "/history",
    response_model=RoleCategoryHistoryList,
    dependencies=[Depends(require(Action.ROLE_CATEGORIES_MANAGE))],
)
async def category_history_endpoint(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db),
) -> RoleCategoryHistoryList:
    rows, total = await activity.list_history(
        session, DEFAULT_ORGANIZATION_ID, activity.ENTITY_ROLE_CATEGORY, limit, offset
    )
    restorable = await activity.restorable_entries(session, DEFAULT_ORGANIZATION_ID, rows)
    items = [
        RoleCategoryHistoryItem(
            id=entry.id,
            created_at=entry.created_at,
            action=entry.action,
            summary=entry.summary,
            user_name=name or ("System" if entry.user_id is None else "A team member"),
            can_restore=entry.id in restorable,
        )
        for entry, name in rows
    ]
    return RoleCategoryHistoryList(items=items, total=total, limit=limit, offset=offset)


@category_router.post(
    "/history/{entry_id}/restore",
    response_model=RoleCategoryOut,
    status_code=201,
    dependencies=[Depends(require(Action.ROLE_CATEGORIES_MANAGE))],
)
async def restore_category_endpoint(
    entry_id: uuid.UUID, session: AsyncSession = Depends(get_db)
) -> RoleCategoryOut:
    entry = await activity.get_entry(session, DEFAULT_ORGANIZATION_ID, entry_id)
    if entry is None or entry.action != activity.ACTION_DELETED or not entry.before:
        raise HTTPException(status_code=404, detail="nothing to restore")
    if entry.id not in await activity.restorable_entries(
        session, DEFAULT_ORGANIZATION_ID, [(entry, None)]
    ):
        raise HTTPException(status_code=409, detail="This category was already put back.")
    if await category_name_exists(session, DEFAULT_ORGANIZATION_ID, entry.before["name"]):
        raise HTTPException(
            status_code=409,
            detail="A category with this name already exists. Rename it first, then restore.",
        )
    category = await restore_category(
        session, DEFAULT_ORGANIZATION_ID, entry.entity_id, entry.before
    )
    await activity.record(
        session,
        DEFAULT_ORGANIZATION_ID,
        category.id,
        activity.ACTION_RESTORED,
        f'Restored "{category.name}"',
        after=activity.category_snapshot(category),
    )
    await session.commit()
    return RoleCategoryOut.model_validate(category)


@category_router.get("/{category_id}", response_model=RoleCategoryOut)
async def get_category_endpoint(
    category_id: uuid.UUID, session: AsyncSession = Depends(get_db)
) -> RoleCategoryOut:
    category = await get_category(session, DEFAULT_ORGANIZATION_ID, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="role category not found")
    return RoleCategoryOut.model_validate(category)


@category_router.patch(
    "/{category_id}",
    response_model=RoleCategoryOut,
    dependencies=[Depends(require(Action.ROLE_CATEGORIES_MANAGE))],
)
async def update_category_endpoint(
    category_id: uuid.UUID, body: RoleCategoryUpdate, session: AsyncSession = Depends(get_db)
) -> RoleCategoryOut:
    existing = await get_category(session, DEFAULT_ORGANIZATION_ID, category_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="role category not found")
    before = activity.category_snapshot(existing)
    category = await update_category(
        session, DEFAULT_ORGANIZATION_ID, category_id, body.model_dump(exclude_unset=True)
    )
    if category is None:
        raise HTTPException(status_code=404, detail="role category not found")
    after = activity.category_snapshot(category)
    summary = activity.describe_edit(before, after)
    if summary:
        await activity.record(
            session,
            DEFAULT_ORGANIZATION_ID,
            category.id,
            activity.ACTION_UPDATED,
            summary,
            before=before,
            after=after,
        )
    await session.commit()
    return RoleCategoryOut.model_validate(category)


@category_router.delete(
    "/{category_id}",
    status_code=204,
    dependencies=[Depends(require(Action.ROLE_CATEGORIES_MANAGE))],
)
async def delete_category_endpoint(
    category_id: uuid.UUID, session: AsyncSession = Depends(get_db)
) -> None:
    existing = await get_category(session, DEFAULT_ORGANIZATION_ID, category_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="role category not found")
    before = activity.category_snapshot(existing)
    await delete_category(session, DEFAULT_ORGANIZATION_ID, category_id)
    await activity.record(
        session,
        DEFAULT_ORGANIZATION_ID,
        category_id,
        activity.ACTION_DELETED,
        f'Deleted "{before["name"]}"',
        before=before,
    )
    await session.commit()


@company_router.post(
    "/{company_id}/role-relevance", response_model=list[RoleRelevanceResultOut], status_code=201
)
async def run_role_relevance_check_endpoint(
    company_id: uuid.UUID, session: AsyncSession = Depends(get_db)
) -> list[RoleRelevanceResultOut]:
    generator = GeminiRoleRelevanceGenerator(get_settings())
    try:
        results = await run_role_relevance_check(
            session, DEFAULT_ORGANIZATION_ID, company_id, generator
        )
    except CompanyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except CompanyNeedsReviewError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (NoContactsError, NoCategoriesConfiguredError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GeminiClientError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    await session.commit()
    return [RoleRelevanceResultOut.model_validate(r) for r in results]


@company_router.get("/{company_id}/role-relevance", response_model=list[RoleRelevanceResultOut])
async def list_role_relevance_endpoint(
    company_id: uuid.UUID, session: AsyncSession = Depends(get_db)
) -> list[RoleRelevanceResultOut]:
    latest = await list_latest_role_relevance(session, DEFAULT_ORGANIZATION_ID, company_id)
    return [RoleRelevanceResultOut.model_validate(r) for r in latest.values()]
