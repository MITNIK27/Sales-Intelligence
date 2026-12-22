"""Who may do what: one table, read by the API (`require(...)`) and sent to the browser so it hides
what a person's role cannot use.

Agreed on 2026-11-24 (Phase 9). Most rows are open to every role for now on purpose; they are listed
so that narrowing one later is a change to this table only, not to routes or screens."""

from enum import StrEnum

from app.modules.auth.models import USER_ROLE_ADMIN, USER_ROLE_MANAGER, USER_ROLE_REP


class Action(StrEnum):
    # The Users page: invite, change roles, disable, handle access requests.
    USERS_MANAGE = "users.manage"
    # Making someone an admin, or changing or disabling an admin.
    USERS_GRANT_ADMIN = "users.grant_admin"
    # What the AI and search calls cost: `/usage/summary` and the cost card on the dashboard, and
    # the context.dev credits a search used (dashboard, a search's summary, its job). Without it a
    # person still sees that a credit limit was reached, never the numbers (the owner,
    # 2026-12-23). The dashboard itself is everyone's home page and stays open.
    USAGE_VIEW = "usage.view"
    # Our offerings: products, buyer profiles, the website sync, coverage, proposals.
    OFFERINGS_MANAGE = "offerings.manage"
    ROLE_CATEGORIES_MANAGE = "role_categories.manage"
    # Documents: upload, new version, rename, offerings, read or summarise again, hide cards.
    DOCUMENTS_MANAGE = "documents.manage"
    # Deleting a document (an upload or one read from Drive). Reps upload, link, view and refer;
    # they never delete (the owner, 2026-12-21).
    DOCUMENTS_DELETE = "documents.delete"
    # Google Drive links (Phase 11): see the list, add a link, and check a link one added oneself.
    DOCUMENTS_ADD_DRIVE_LINK = "documents.add_drive_link"
    # Google Drive links: check every link, stop a check, pause, change the business unit, remove
    # a link, take a file out or bring it back.
    DOCUMENTS_MANAGE_DRIVE = "documents.manage_drive"
    # Work on many companies at once that spends credits: scrape all, verify all, bulk confirm,
    # qualify a whole run.
    BULK_JOBS = "bulk.jobs"
    # Mark many companies "not a fit" at once.
    BULK_DISMISS = "bulk.dismiss"
    # The Monitor tab: whether the API and the worker are running, jobs, errors and the logs. The
    # logs can hold company and contact names, so this is not for managers or reps.
    SYSTEM_VIEW = "system.view"
    # The team's default writing style, used by anyone who has not set their own. Everyone sets
    # their own style; that needs no action here.
    WRITING_DEFAULTS_MANAGE = "writing_defaults.manage"
    # The search on Our Offerings (Phase 12): ask questions answered from our own material, and see
    # one's own earlier searches. Each question is one Gemini call.
    KNOWLEDGE_SEARCH = "knowledge.search"
    # Team activity and system health on the dashboard: the recent-activity feed (every search,
    # draft and message across the team) and enrichment failures and provider errors. Admins only,
    # like the Monitor (the owner, 2026-12-23).
    ACTIVITY_VIEW = "activity.view"


_EVERYONE = (USER_ROLE_ADMIN, USER_ROLE_MANAGER, USER_ROLE_REP)
_LEADS = (USER_ROLE_ADMIN, USER_ROLE_MANAGER)

PERMISSIONS: dict[Action, tuple[str, ...]] = {
    Action.USERS_MANAGE: _LEADS,
    Action.USERS_GRANT_ADMIN: (USER_ROLE_ADMIN,),
    Action.USAGE_VIEW: _LEADS,
    Action.OFFERINGS_MANAGE: _EVERYONE,
    Action.ROLE_CATEGORIES_MANAGE: _EVERYONE,
    Action.DOCUMENTS_MANAGE: _EVERYONE,
    Action.DOCUMENTS_DELETE: _LEADS,
    Action.DOCUMENTS_ADD_DRIVE_LINK: _EVERYONE,
    Action.DOCUMENTS_MANAGE_DRIVE: _LEADS,
    Action.BULK_JOBS: _EVERYONE,
    Action.BULK_DISMISS: _EVERYONE,
    Action.SYSTEM_VIEW: (USER_ROLE_ADMIN,),
    Action.WRITING_DEFAULTS_MANAGE: _LEADS,
    Action.KNOWLEDGE_SEARCH: _EVERYONE,
    Action.ACTIVITY_VIEW: (USER_ROLE_ADMIN,),
}


def allowed(role: str, action: Action) -> bool:
    return role in PERMISSIONS.get(action, ())


def actions_for(role: str) -> list[str]:
    """Every action this role may take, for the browser."""
    return sorted(action.value for action, roles in PERMISSIONS.items() if role in roles)
