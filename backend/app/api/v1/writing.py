"""Each person's writing style (Phase 1, 3/4) and learning from their edits (4/4). Anyone sets their
own; managers and admins set the team default (`writing_defaults.manage`) and see who learns from
their edits. Proposing or changing a style calls one model (Gemini, since example emails can hold
personal data); learning runs in the worker; everything else is code."""

import uuid
from dataclasses import asdict

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.tenancy import DEFAULT_ORGANIZATION_ID
from app.db.session import get_db
from app.modules.auth.deps import signed_in
from app.modules.auth.models import User
from app.modules.auth.permissions import Action, allowed
from app.modules.draft.models import DRAFT_TYPES
from app.modules.llm.structured import StructuredLLM, build_structured_llm
from app.modules.writing import built_in, learning
from app.modules.writing.files import StyleFileError, read_style_file
from app.modules.writing.models import MAX_ACCEPTED_RULES, WritingProfile
from app.modules.writing.personal import replace_personal_details
from app.modules.writing.schemas import (
    BuiltInStyleOut,
    ExampleCandidateOut,
    LearnedRuleEditRequest,
    LearnedRuleOut,
    LearningOut,
    LearningRunOut,
    LearningSettingsIn,
    MonthOfEditsOut,
    PersonalDetailOut,
    Scope,
    StyleChangeRequest,
    StyleCheckOut,
    StyleEditRequest,
    StyleFileOut,
    StyleProposeRequest,
    StyleStarterOut,
    StyleTextIn,
    TeamLearnerOut,
    WritingProfileOut,
    WritingStylesOut,
)
from app.modules.writing.service import (
    PersonalDetailsFoundError,
    StyleInputs,
    StyleNotWrittenError,
    WritingProfileLockedError,
    WritingProfileNotFoundError,
    approve_style,
    change_style,
    discard_style,
    edit_style,
    effective_style,
    get_profile,
    list_profiles,
    personal_details_in,
    propose_style,
    render_sample,
    restore_style,
)

router = APIRouter(prefix="/writing-styles", tags=["writing"])


def style_llm() -> StructuredLLM:
    """Gemini only: the person's notes and example emails may hold personal data (G1)."""
    return build_structured_llm(get_settings(), order="gemini", personal_data=True)


def _out(profile: WritingProfile) -> WritingProfileOut:
    out = WritingProfileOut.model_validate(profile)
    out.samples = {
        draft_type: sample
        for draft_type in DRAFT_TYPES
        if (sample := render_sample(profile, draft_type)) is not None
    }
    return out


def _owner_for(scope: Scope, user: User) -> uuid.UUID | None:
    return None if scope == "team" else user.id


def _may_edit(owner: uuid.UUID | None, user: User) -> bool:
    if owner is None:
        return allowed(user.role, Action.WRITING_DEFAULTS_MANAGE)
    return owner == user.id


async def _own_profile(
    session: AsyncSession, profile_id: uuid.UUID, user: User, *, to_edit: bool
) -> WritingProfile:
    """A person reaches their own versions and the team's; only managers and admins change the
    team's. Someone else's style reads as not found."""
    try:
        profile = await get_profile(session, DEFAULT_ORGANIZATION_ID, profile_id)
    except WritingProfileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if profile.user_id is not None and profile.user_id != user.id:
        raise HTTPException(status_code=404, detail=f"writing style {profile_id} not found")
    if to_edit and not _may_edit(profile.user_id, user):
        raise HTTPException(
            status_code=403, detail="Only a manager or an admin can change the team's style."
        )
    return profile


@router.get("", response_model=WritingStylesOut)
async def list_styles_endpoint(
    scope: Scope = Query("mine"),
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> WritingStylesOut:
    owner = _owner_for(scope, user)
    versions = await list_profiles(session, DEFAULT_ORGANIZATION_ID, owner)
    in_use, source = await effective_style(session, DEFAULT_ORGANIZATION_ID, user.id)
    return WritingStylesOut(
        scope=scope,
        can_edit=_may_edit(owner, user),
        versions=[_out(v) for v in versions],
        in_use=source or "built_in",
        in_use_id=in_use.id if in_use else None,
    )


@router.get("/built-in", response_model=BuiltInStyleOut)
async def built_in_style_endpoint() -> BuiltInStyleOut:
    """How emails are written today for anyone without an approved style. Code only."""
    style = built_in.built_in_style()
    return BuiltInStyleOut(
        **asdict(style),
        starter=StyleStarterOut(
            description=built_in.starter_description(),
            tone=built_in.STARTER_TONE,
            max_lines=style.max_lines,
            greeting=built_in.STARTER_GREETING,
            preferred_ask=built_in.STARTER_ASK,
        ),
    )


@router.post("/check", response_model=StyleCheckOut)
async def check_personal_details_endpoint(body: StyleTextIn) -> StyleCheckOut:
    """Names, emails and phone numbers in the text, before anything is sent anywhere."""
    inputs = StyleInputs(body.description, body.example_emails, "plain", 7, "", "", "", [])
    return StyleCheckOut(
        found=[PersonalDetailOut(kind=f.kind, text=f.text) for f in personal_details_in(inputs)],
        description=replace_personal_details(body.description),
        example_emails=[replace_personal_details(e) for e in body.example_emails],
    )


@router.post("/read-file", response_model=StyleFileOut)
async def read_file_endpoint(file: UploadFile = File(...)) -> StyleFileOut:
    data = await file.read()
    try:
        return StyleFileOut(text=read_style_file(file.filename or "", data))
    except StyleFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("", response_model=WritingProfileOut, status_code=201)
async def propose_style_endpoint(
    body: StyleProposeRequest,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> WritingProfileOut:
    owner = _owner_for(body.scope, user)
    if not _may_edit(owner, user):
        raise HTTPException(
            status_code=403, detail="Only a manager or an admin can set the team's style."
        )
    inputs = StyleInputs(
        description=body.description,
        example_emails=body.example_emails,
        tone=body.tone,
        max_lines=body.max_lines,
        greeting=body.greeting,
        sign_off=body.sign_off,
        preferred_ask=body.preferred_ask,
        audience_roles=body.audience_roles,
    )
    try:
        profile = await propose_style(
            session,
            DEFAULT_ORGANIZATION_ID,
            owner,
            inputs,
            style_llm(),
            keep_personal_details=body.keep_personal_details,
        )
    except PersonalDetailsFoundError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Names, emails or phone numbers were found. Replace them or keep them.",
                "found": [{"kind": f.kind, "text": f.text} for f in exc.found],
            },
        ) from exc
    except StyleNotWrittenError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    await session.commit()
    return _out(profile)


@router.patch("/{profile_id}", response_model=WritingProfileOut)
async def edit_style_endpoint(
    profile_id: uuid.UUID,
    body: StyleEditRequest,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> WritingProfileOut:
    await _own_profile(session, profile_id, user, to_edit=True)
    try:
        profile = await edit_style(session, DEFAULT_ORGANIZATION_ID, profile_id, body.changes())
    except WritingProfileLockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await session.commit()
    return _out(profile)


@router.post("/{profile_id}/change", response_model=WritingProfileOut, status_code=201)
async def change_style_endpoint(
    profile_id: uuid.UUID,
    body: StyleChangeRequest,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> WritingProfileOut:
    await _own_profile(session, profile_id, user, to_edit=True)
    try:
        profile = await change_style(
            session, DEFAULT_ORGANIZATION_ID, profile_id, body.request, style_llm()
        )
    except StyleNotWrittenError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    await session.commit()
    return _out(profile)


@router.post("/{profile_id}/approve", response_model=WritingProfileOut)
async def approve_style_endpoint(
    profile_id: uuid.UUID,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> WritingProfileOut:
    await _own_profile(session, profile_id, user, to_edit=True)
    try:
        profile = await approve_style(session, DEFAULT_ORGANIZATION_ID, profile_id)
    except WritingProfileLockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return _out(profile)


@router.post("/{profile_id}/discard", response_model=WritingProfileOut)
async def discard_style_endpoint(
    profile_id: uuid.UUID,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> WritingProfileOut:
    await _own_profile(session, profile_id, user, to_edit=True)
    try:
        profile = await discard_style(session, DEFAULT_ORGANIZATION_ID, profile_id)
    except WritingProfileLockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return _out(profile)


@router.post("/{profile_id}/restore", response_model=WritingProfileOut, status_code=201)
async def restore_style_endpoint(
    profile_id: uuid.UUID,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> WritingProfileOut:
    await _own_profile(session, profile_id, user, to_edit=True)
    try:
        profile = await restore_style(session, DEFAULT_ORGANIZATION_ID, profile_id)
    except WritingProfileLockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return _out(profile)


# --- learning from edits (Phase 1, 4/4) -----------------------------------------------------------
# Every route works on the signed-in person's own settings and rules: nobody turns learning on, or
# decides a learned rule, for someone else. Managers may only see who has it on.


async def _learning_out(session: AsyncSession, user: User) -> LearningOut:
    org = DEFAULT_ORGANIZATION_ID
    settings = await learning.get_settings_for(session, org, user.id)
    run = await learning.latest_run(session, org, user.id)
    examples = await learning.example_candidates(session, org, user.id, run) if run else []
    since = None
    if settings is not None:
        moments = [m for m in (settings.enabled_at, settings.last_run_at) if m is not None]
        since = max(moments) if moments else None
    return LearningOut(
        learn_from_edits=bool(settings and settings.learn_from_edits),
        cadence=settings.cadence if settings else "every_5",  # type: ignore[arg-type]
        share_for_training=bool(settings and settings.share_for_training),
        last_run_at=settings.last_run_at if settings else None,
        waiting=await learning.learning_waiting(session, user.id),
        sent_since_last=await learning.sent_since(session, org, user.id, since),
        every_n_sent=learning.EVERY_N_SENT,
        max_accepted=MAX_ACCEPTED_RULES,
        rules=[
            LearnedRuleOut.model_validate(r)
            for r in await learning.list_rules(session, org, user.id)
        ],
        latest_run=LearningRunOut.model_validate(run) if run else None,
        examples=[
            ExampleCandidateOut(
                draft_id=d.id, subject=d.sent_subject, body=d.sent_body or "", sent_at=d.sent_at
            )
            for d in examples
        ],
        trend=[
            MonthOfEditsOut(month=m.month, emails=m.emails, average_share=m.average_share)
            for m in await learning.edit_trend(session, org, user.id)
        ],
    )


@router.get("/learning", response_model=LearningOut)
async def learning_endpoint(
    user: User = Depends(signed_in), session: AsyncSession = Depends(get_db)
) -> LearningOut:
    return await _learning_out(session, user)


@router.put("/learning/settings", response_model=LearningOut)
async def learning_settings_endpoint(
    body: LearningSettingsIn,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> LearningOut:
    await learning.update_settings(
        session,
        DEFAULT_ORGANIZATION_ID,
        user.id,
        learn_from_edits=body.learn_from_edits,
        cadence=body.cadence,
        share_for_training=body.share_for_training,
    )
    await session.commit()
    return await _learning_out(session, user)


@router.post("/learning/run", response_model=LearningOut, status_code=202)
async def learn_now_endpoint(
    user: User = Depends(signed_in), session: AsyncSession = Depends(get_db)
) -> LearningOut:
    """Queues one reading of the person's edits; the worker calls the model (Gemini)."""
    try:
        await learning.learn_now(session, DEFAULT_ORGANIZATION_ID, user.id)
    except (learning.LearningOffError, learning.LearningQueuedError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return await _learning_out(session, user)


async def _decide(
    session: AsyncSession, user: User, rule_id: uuid.UUID, action: str, text: str = ""
) -> LearnedRuleOut:
    org = DEFAULT_ORGANIZATION_ID
    try:
        if action == "accept":
            rule = await learning.accept_rule(session, org, user.id, rule_id)
        elif action == "remove":
            rule = await learning.remove_rule(session, org, user.id, rule_id)
        else:
            rule = await learning.edit_rule(session, org, user.id, rule_id, text)
    except learning.LearnedRuleNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except learning.LearnedRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return LearnedRuleOut.model_validate(rule)


@router.patch("/learned-rules/{rule_id}", response_model=LearnedRuleOut)
async def edit_learned_rule_endpoint(
    rule_id: uuid.UUID,
    body: LearnedRuleEditRequest,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> LearnedRuleOut:
    return await _decide(session, user, rule_id, "edit", body.text)


@router.post("/learned-rules/{rule_id}/accept", response_model=LearnedRuleOut)
async def accept_learned_rule_endpoint(
    rule_id: uuid.UUID,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> LearnedRuleOut:
    return await _decide(session, user, rule_id, "accept")


@router.post("/learned-rules/{rule_id}/remove", response_model=LearnedRuleOut)
async def remove_learned_rule_endpoint(
    rule_id: uuid.UUID,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> LearnedRuleOut:
    return await _decide(session, user, rule_id, "remove")


@router.get("/learning/team", response_model=list[TeamLearnerOut])
async def team_learning_endpoint(
    user: User = Depends(signed_in), session: AsyncSession = Depends(get_db)
) -> list[TeamLearnerOut]:
    """Who has learning from edits on, for managers and admins. Read only."""
    if not allowed(user.role, Action.WRITING_DEFAULTS_MANAGE):
        raise HTTPException(status_code=403, detail="Only a manager or an admin can see this.")
    return [
        TeamLearnerOut(
            user_id=t.user_id,
            name=t.name,
            cadence=t.cadence,  # type: ignore[arg-type]
            last_run_at=t.last_run_at,
        )
        for t in await learning.team_learning(session, DEFAULT_ORGANIZATION_ID)
    ]
