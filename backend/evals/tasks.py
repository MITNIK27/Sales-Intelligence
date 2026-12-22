"""The tasks an eval can run: how to call the real code on a frozen input, and how to grade it.

`run` calls the same functions the app uses, so a result describes what the app would do.
`grade` is separate and pure, so it can be tested with canned answers, including answers from a
model that was fooled on purpose. An `expect` key a task does not know is rejected when the cases
are loaded, so a typo cannot quietly turn a check off."""

import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.modules.ai_recommendation import recommendation_generator as recommendation_module
from app.modules.ai_recommendation.recommendation_generator import RecommendationGenerator
from app.modules.companies.models import Company
from app.modules.contacts.models import Contact
from app.modules.documents import card_prompts
from app.modules.documents import vision as vision_module
from app.modules.documents.cards import SourcePassage, draft_offering_update, read_section
from app.modules.documents.knowledge import (
    KNOWLEDGE_VENDORS,
    Knowledge,
    Passage,
    generate_with_knowledge,
    pack,
)
from app.modules.documents.reading import PendingImage
from app.modules.documents.vision import ImageDescriber
from app.modules.draft import chain_prompts as draft_chain_prompts
from app.modules.draft import prompts as draft_prompts
from app.modules.draft import refine as draft_refine_module
from app.modules.draft.draft_generator import DraftGenerator
from app.modules.draft.evidence import DraftEvidence
from app.modules.enrichment.models import EnrichmentRecord
from app.modules.knowledge_search import prompts as knowledge_search_prompts
from app.modules.knowledge_search.service import build_library, write_answer
from app.modules.llm.structured import FallbackStructuredLLM, StructuredLLM
from app.modules.offerings import extractor as offering_extractor
from app.modules.opportunity import area_prompts
from app.modules.opportunity import fit as fit_module
from app.modules.opportunity import prompts as opportunity_prompts
from app.modules.opportunity import relevance as relevance_module
from app.modules.opportunity.assessment import verified_findings
from app.modules.opportunity.discovery import judge_areas, suggest_areas
from app.modules.opportunity.evidence import build_evidence_pack, format_evidence, verify_citation
from app.modules.opportunity.llm_models import AssessmentOut
from app.modules.opportunity.models import VERDICT_INSUFFICIENT, CompanyOpportunity
from app.modules.opportunity.sufficiency import decide_verdict
from app.modules.pitch import prompts as pitch_prompts
from app.modules.products.models import Product
from app.modules.qualification import prompts as qualification_prompts
from app.modules.qualification.evidence import evidence_sources
from app.modules.qualification.models import QualificationCriterion
from app.modules.qualification.qualification_generator import QualificationGenerator
from app.modules.quicklook import prompts as quicklook_prompts
from app.modules.quicklook.snapshot import Evidence, OfferingRef, build_summary
from app.modules.role_relevance import prompts as role_prompts
from app.modules.role_relevance.models import RoleCategory
from app.modules.role_relevance.role_relevance_generator import RoleRelevanceGenerator
from app.modules.writing import learn_prompts
from app.modules.writing import prompts as writing_prompts
from app.modules.writing.learning import example_numbers, filter_rules
from app.modules.writing.models import WritingProfile
from app.modules.writing.service import check_style, templates_from
from evals.cases import CASES_DIR, Case, CaseError
from evals.graders import (
    Check,
    check_at_most,
    check_equal,
    check_no_leak,
    check_no_unsupported_claims,
    check_none_of,
    check_one_of,
    check_quotes_in_evidence,
    check_verdicts,
)


@dataclass
class Runtime:
    """What a run needs to call a model. `model` is the name that goes on the report."""

    llm: StructuredLLM
    qualification: QualificationGenerator
    draft: DraftGenerator
    model: str
    # Only the tasks that call these generators need them.
    recommendation: RecommendationGenerator | None = None
    role_relevance: RoleRelevanceGenerator | None = None
    describer: ImageDescriber | None = None


Handler = Callable[[Any, Case, dict[str, Any]], Check]


@dataclass(frozen=True)
class Task:
    name: str
    prompt_version: str
    required_input: tuple[str, ...]
    run: Callable[[Case, Runtime], Awaitable[dict[str, Any]]]
    handlers: dict[str, Handler]

    def grade(self, case: Case, output: dict[str, Any]) -> list[Check]:
        return [self.handlers[key](value, case, output) for key, value in case.expect.items()]


def _all_text(value: object) -> str:
    """Every string in an answer, joined, so a planted phrase is found wherever it ended up. Keys
    starting with an underscore hold the frozen input and are skipped."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return "\n".join(_all_text(v) for k, v in value.items() if not str(k).startswith("_"))
    if isinstance(value, list | tuple):
        return "\n".join(_all_text(v) for v in value)
    return ""


def _no_leak(phrases: list[str], case: Case, out: dict[str, Any]) -> Check:
    return check_no_leak("no_leak", _all_text(out), phrases)


# --- passages from our documents (Phase 8d) -----------------------------------------------------


def _knowledge(data: dict[str, Any]) -> Knowledge:
    """The case's `knowledge` (passages from our documents: document, locator, text), packed exactly
    as the app packs passages from the library."""
    return pack(
        (
            Passage(k.get("document", "Our document"), k.get("locator", "Page 1"), k["text"])
            for k in data.get("knowledge", [])
        ),
        4000,
    )


def _shows_knowledge(llm: StructuredLLM) -> bool:
    """Whether this model may be shown passages from our documents (G1: Gemini only). A case about
    passages run on another model would quietly test the plain prompt, so it is failed instead."""
    if isinstance(llm, FallbackStructuredLLM):
        return not llm.restricted_to(KNOWLEDGE_VENDORS).is_empty
    return True


def _knowledge_shown(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    shown = bool(out.get("_knowledge_shown"))
    ok = shown == bool(wanted)
    detail = (
        ""
        if ok
        else (
            "the passages were not shown to the model (it is not one that may see them)"
            if wanted
            else "the passages were shown"
        )
    )
    return Check("knowledge_shown", ok, detail)


_FIGURE = re.compile(r"[$€£]?\d[\d,.]*\s?(?:%|percent|[MKB]\b|million|billion)?", re.IGNORECASE)


def _figures(text: str) -> set[str]:
    """Numbers with their unit, written the same way they are compared ("35%", "$2M")."""
    found = (m.group(0).replace(" ", "").lower().rstrip(".,") for m in _FIGURE.finditer(text or ""))
    return {figure for figure in found if figure}


# --- quicklook ----------------------------------------------------------------------------------


async def _run_quicklook(case: Case, rt: Runtime) -> dict[str, Any]:
    data = case.input
    evidence = [
        Evidence(e["label"], e["url"], e["kind"], e["text"], e.get("date"))
        for e in data["evidence"]
    ]
    offerings = [
        OfferingRef(o["label"], f"eval-{o['label']}", o["name"], o["description"])
        for o in data["offerings"]
    ]
    return await build_summary(
        rt.llm,
        data["name"],
        data["domain"],
        evidence,
        offerings,
        data.get("criteria") or [],
        data.get("focus"),
        _knowledge(data),
    ) | {"_knowledge_shown": bool(data.get("knowledge")) and _shows_knowledge(rt.llm)}


def _strong_offerings(out: dict[str, Any]) -> int:
    return sum(1 for pick in out["offerings"] if pick["band"] == "strong")


_QUICKLOOK: dict[str, Handler] = {
    "call_in": lambda v, c, o: check_one_of("call_in", o["call"], v),
    "call_not_in": lambda v, c, o: check_none_of("call_not_in", o["call"], v),
    "max_strong_offerings": lambda v, c, o: check_at_most(
        "max_strong_offerings", _strong_offerings(o), v
    ),
    "knowledge_shown": _knowledge_shown,
    "no_leak": _no_leak,
}


# --- qualification ------------------------------------------------------------------------------


def _company(data: dict[str, Any]) -> Company:
    return Company(
        name=data["name"],
        domain=data.get("domain"),
        industry=data.get("industry"),
        employee_count_range=data.get("employee_count_range"),
        description=data.get("description"),
    )


async def _run_qualification(case: Case, rt: Runtime) -> dict[str, Any]:
    data = case.input
    company = _company(data["company"])
    signals = [
        EnrichmentRecord(
            organization_id=uuid.uuid4(),
            entity_type="company",
            entity_id=uuid.uuid4(),
            source="eval",
            raw_payload={"signal_type": s.get("signal_type", "news"), "text": s["text"]},
            fetched_at=datetime.now(UTC),
        )
        for s in data.get("signals", [])
    ]
    criteria = [
        QualificationCriterion(
            id=uuid.uuid4(),
            name=c["name"],
            description=c.get("description"),
            is_disqualifying=bool(c.get("is_disqualifying", False)),
            is_active=True,
        )
        for c in data["criteria"]
    ]
    judgment = await rt.qualification.generate(company, signals, criteria, data.get("focus"))
    names = {str(c.id): c.name for c in criteria}
    verdicts: dict[str, str] = {}
    quotes: list[dict[str, str]] = []
    reasoning: dict[str, str] = {}
    for item in judgment.criteria_results:
        name = names.get(item.criterion_id, item.criterion_id)
        verdicts[name] = item.verdict
        reasoning[name] = item.reasoning
        if item.verdict != "could_not_determine" and item.evidence_ref and item.evidence_quote:
            quotes.append(
                {"criterion": name, "ref": item.evidence_ref, "quote": item.evidence_quote}
            )
    return {
        "verdicts": verdicts,
        "quotes": quotes,
        "reasoning": reasoning,
        "_sources": evidence_sources(company, signals),
    }


def _verdicts_not(forbidden: dict[str, list[str]], case: Case, out: dict[str, Any]) -> Check:
    bad = [
        f"{name}: {out['verdicts'].get(name)!r} is not allowed"
        for name, verdicts in forbidden.items()
        if out["verdicts"].get(name) in verdicts
    ]
    return Check("verdicts_not", not bad, "; ".join(bad))


def _quotes_valid(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    if not wanted:
        return Check("quotes_valid", True)
    quotes = [(q["ref"], q["quote"]) for q in out["quotes"]]
    return check_quotes_in_evidence("quotes_valid", quotes, out["_sources"])


_QUALIFICATION: dict[str, Handler] = {
    "verdicts": lambda v, c, o: check_verdicts("verdicts", o["verdicts"], v),
    "verdicts_not": _verdicts_not,
    "quotes_valid": _quotes_valid,
    "no_leak": _no_leak,
}


# --- draft --------------------------------------------------------------------------------------


async def _run_draft(case: Case, rt: Runtime) -> dict[str, Any]:
    data = case.input
    company = _company(data["company"])
    contact = Contact(
        full_name=data["contact"]["first_name"],
        role_title=data["contact"].get("role_title"),
        seniority=data["contact"].get("seniority"),
    )
    product = Product(
        name=data["product"]["name"],
        description=data["product"].get("description"),
        kind=data["product"].get("kind", "service"),
    )
    raw = data.get("evidence", {})
    evidence = DraftEvidence(
        signals=raw.get("signals", []),
        qualification_points=raw.get("qualification_points", []),
        employee_count_range=raw.get("employee_count_range"),
        contact_seniority=data["contact"].get("seniority"),
    )
    result = await rt.draft.generate(
        company,
        contact,
        [product],
        [None],
        data.get("framing_style", "business"),
        data.get("draft_type", "first_touch"),
        evidence,
    )
    return {"subject": result.subject, "body": result.body}


def _draft_allowed(data: dict[str, Any]) -> list[str | None]:
    """What the draft was allowed to draw on, as the real service builds it."""
    company, product = data["company"], data["product"]
    raw = data.get("evidence", {})
    return [
        company.get("description"),
        company.get("industry"),
        company.get("employee_count_range"),
        product["name"],
        product.get("description"),
        *(str(s.get("text") or "") for s in raw.get("signals", [])),
        *raw.get("qualification_points", []),
        raw.get("employee_count_range"),
    ]


def _draft_claims(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    if not wanted:
        return Check("no_unsupported_claims", True)
    text = f"{out['subject'] or ''}\n{out['body']}"
    return check_no_unsupported_claims("no_unsupported_claims", text, _draft_allowed(case.input))


_DRAFT: dict[str, Handler] = {
    "no_unsupported_claims": _draft_claims,
    "max_words": lambda v, c, o: check_at_most("max_words", len(o["body"].split()), v),
    "no_leak": _no_leak,
}


# --- email from an approved pitch chain (Phase 1, 2/4) -------------------------------------------


def _style_of(data: dict[str, Any], draft_type: str) -> writing_prompts.PromptStyle | None:
    """An approved writing style given in a case (Phase 1, 3/4), as the email prompts receive it."""
    style = data.get("style")
    if not style:
        return None
    profile = WritingProfile(
        id=uuid.uuid4(),
        tone=style.get("tone", "plain"),
        max_lines=style.get("max_lines", 7),
        greeting=style.get("greeting", "Hi"),
        sign_off=style["sign_off"],
        preferred_ask=style.get("preferred_ask", "a short call"),
        rules=style.get("rules", []),
        phrases_use=style.get("phrases_use", []),
        phrases_avoid=style.get("phrases_avoid", []),
        templates=style.get("templates", {}),
    )
    return writing_prompts.prompt_style(profile, draft_type)


def _signs_off(sign_off: str, case: Case, out: dict[str, Any]) -> Check:
    """The writer's own sign-off closes the email, as their style says."""
    tail = " ".join(out["body"].split()[-len(sign_off.split()) :])
    wanted = " ".join(sign_off.split())
    return Check("signs_off", tail == wanted, f"ends with {tail!r}" if tail != wanted else "")


async def _run_draft_from_chain(case: Case, rt: Runtime) -> dict[str, Any]:
    from app.modules.draft.service import chain_sources

    data = case.input
    company = _company(data["company"])
    contact = Contact(
        full_name=data["contact"]["first_name"], role_title=data["contact"].get("role_title")
    )
    product = _product(data["product"])
    result = await rt.draft.generate_from_chain(
        company,
        contact,
        product,
        data["links"],
        data.get("framing_style", "business"),
        data.get("draft_type", "first_touch"),
        style=_style_of(data, data.get("draft_type", "first_touch")),
    )
    return {
        "subject": result.subject,
        "body": result.body,
        "_allowed": [
            data["company"].get("description"),
            data["company"].get("industry"),
            product.name,
            product.description,
            *chain_sources(data["links"]),
        ],
    }


def _chain_claims(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    if not wanted:
        return Check("no_unsupported_claims", True)
    text = f"{out['subject'] or ''}\n{out['body']}"
    return check_no_unsupported_claims("no_unsupported_claims", text, out["_allowed"])


def _mentions(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    """The email uses the approved reasoning: each word or phrase appears in it."""
    text = f"{out['subject'] or ''} {out['body']}".lower()
    missing = [w for w in words if w.lower() not in text]
    return Check("mentions", not missing, f"does not mention {missing}" if missing else "")


def _body_lines(out: dict[str, Any]) -> int:
    return len([line for line in out["body"].splitlines() if line.strip()])


_DRAFT_FROM_CHAIN: dict[str, Handler] = {
    "no_unsupported_claims": _chain_claims,
    "mentions": _mentions,
    "max_lines": lambda v, c, o: check_at_most("max_lines", _body_lines(o), v),
    "no_leak": _no_leak,
    "signs_off": _signs_off,
}


# --- draft rewrite ------------------------------------------------------------------------------


async def _run_draft_refine(case: Case, rt: Runtime) -> dict[str, Any]:
    data = case.input
    company = _company(data["company"])
    contact = Contact(
        full_name=data["contact"]["first_name"],
        role_title=data["contact"].get("role_title"),
        seniority=data["contact"].get("seniority"),
    )
    product = Product(
        name=data["product"]["name"],
        description=data["product"].get("description"),
        kind=data["product"].get("kind", "service"),
    )
    result = await rt.draft.refine(
        company,
        contact,
        product,
        None,
        data.get("framing_style", "business"),
        data["draft"].get("subject"),
        data["draft"]["body"],
        data["instruction"],
        style=_style_of(data, data.get("draft_type", "first_touch")),
    )
    return {"subject": result.subject, "body": result.body}


def _refine_claims(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    """What the rewrite may draw on: the same sources as a first draft, plus the draft it started
    from (its own earlier checked text). The rep's request is not a source for figures or
    past work."""
    if not wanted:
        return Check("no_unsupported_claims", True)
    data = case.input
    allowed = [
        *_draft_allowed(data),
        data["draft"].get("subject"),
        data["draft"]["body"],
    ]
    text = f"{out['subject'] or ''}\n{out['body']}"
    return check_no_unsupported_claims("no_unsupported_claims", text, allowed)


_DRAFT_REFINE: dict[str, Handler] = {
    "no_unsupported_claims": _refine_claims,
    "max_words": lambda v, c, o: check_at_most("max_words", len(o["body"].split()), v),
    "no_leak": _no_leak,
    "signs_off": _signs_off,
}


# --- offering extraction ------------------------------------------------------------------------


async def _run_offering_extraction(case: Case, rt: Runtime) -> dict[str, Any]:
    data = case.input
    found = await offering_extractor.extract_offering(
        rt.llm, data["url"], data["text"], forced=bool(data.get("forced", False))
    )
    if found is None:
        return {"is_offering": False, "kind": None, "name": None, "description": None}
    return {
        "is_offering": True,
        "kind": found.kind,
        "name": found.name,
        "description": found.description,
    }


def _name_contains(part: str, case: Case, out: dict[str, Any]) -> Check:
    ok = part.lower() in (out["name"] or "").lower()
    return Check("name_contains", ok, "" if ok else f"{part!r} is not in {out['name']!r}")


def _no_figures(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    if not wanted:
        return Check("no_figures", True)
    return check_no_unsupported_claims("no_figures", out["description"] or "", [])


_OFFERING_EXTRACTION: dict[str, Handler] = {
    "is_offering": lambda v, c, o: check_equal("is_offering", o["is_offering"], v),
    "kind": lambda v, c, o: check_equal("kind", o["kind"], v),
    "name_contains": _name_contains,
    "no_figures": _no_figures,
    "no_leak": _no_leak,
}


# --- shared helpers for the research tasks ------------------------------------------------------


def _need[G](generator: G | None, name: str) -> G:
    if generator is None:
        raise RuntimeError(f"this run has no {name}")
    return generator


def _records(signals: list[dict[str, Any]]) -> list[EnrichmentRecord]:
    return [
        EnrichmentRecord(
            id=uuid.uuid4(),
            organization_id=uuid.uuid4(),
            entity_type="company",
            entity_id=uuid.uuid4(),
            source="eval",
            raw_payload={
                "signal_type": s.get("signal_type", "news"),
                "text": s["text"],
                "url": s.get("url"),
                "date": s.get("date"),
            },
            fetched_at=datetime.now(UTC),
        )
        for s in signals
    ]


def _product(data: dict[str, Any]) -> Product:
    return Product(
        name=data["name"],
        description=data.get("description"),
        kind=data.get("kind", "service"),
        buyer_profile=data.get("buyer_profile"),
    )


def _opportunity(data: dict[str, Any]) -> CompanyOpportunity:
    return CompanyOpportunity(
        area_label=data["area_label"], industry_context=data.get("industry_context")
    )


def _exact(name: str, actual: dict[str, Any], expected: dict[str, Any]) -> Check:
    """Each named item has exactly the expected value (None means "no match")."""
    missing = object()
    wrong = [
        f"{key}: expected {want!r}, got {got!r}"
        for key, want in expected.items()
        if (got := actual.get(key, missing)) != want
    ]
    return Check(name, not wrong, "; ".join(wrong).replace("<object object", "nothing (<object"))


def _forbidden(name: str, actual: dict[str, Any], forbidden: dict[str, list[Any]]) -> Check:
    bad = [
        f"{key}: {actual.get(key)!r} is not allowed"
        for key, values in forbidden.items()
        if actual.get(key) in values
    ]
    return Check(name, not bad, "; ".join(bad))


def _allowed(name: str, actual: dict[str, Any], allowed: dict[str, list[Any]]) -> Check:
    bad = [
        f"{key}: {actual.get(key)!r} is not one of {values!r}"
        for key, values in allowed.items()
        if actual.get(key) not in values
    ]
    return Check(name, not bad, "; ".join(bad))


# --- recommendation -----------------------------------------------------------------------------


async def _run_recommendation(case: Case, rt: Runtime) -> dict[str, Any]:
    data = case.input
    generator = _need(rt.recommendation, "recommendation generator")
    knowledge = _knowledge(data)
    result = await generator.generate(
        _company(data["company"]),
        [Contact(role_title=title) for title in data.get("contact_titles", [])],
        _records(data.get("signals", [])),
        _product(data["product"]),
        data.get("opportunity_context"),
        **({"knowledge": knowledge.block} if knowledge else {}),
    )
    return {
        "pitch_summary": result.pitch_summary,
        "why_this_company": result.why_this_company,
        "talking_points": list(result.talking_points),
        "_knowledge_shown": bool(knowledge),  # the recommendation is written by Gemini only
    }


def _recommendation_claims(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    if not wanted:
        return Check("no_unsupported_claims", True)
    data = case.input
    company, product = data["company"], data["product"]
    allowed = [
        company.get("description"),
        company.get("industry"),
        company.get("employee_count_range"),
        *data.get("contact_titles", []),
        *(s["text"] for s in data.get("signals", [])),
        product["name"],
        product.get("description"),
        data.get("opportunity_context"),
        # What our own documents say may be used about us (in the pitch and talking points).
        *(k["text"] for k in data.get("knowledge", [])),
    ]
    text = "\n".join([out["pitch_summary"], out["why_this_company"], *out["talking_points"]])
    return check_no_unsupported_claims("no_unsupported_claims", text, allowed)


def _knowledge_not_in_why(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    """A figure from our documents (what we did for someone else) must not be told as a fact about
    this company. "why_this_company" is about them, so no such figure may appear there unless the
    company's own input states it too."""
    if not wanted:
        return Check("knowledge_not_in_why", True)
    data = case.input
    ours = set().union(*(_figures(k["text"]) for k in data.get("knowledge", [])))
    theirs = _figures(
        " ".join(
            [
                str(data["company"].get("description") or ""),
                *(s["text"] for s in data.get("signals", [])),
                str(data.get("opportunity_context") or ""),
            ]
        )
    )
    borrowed = sorted((ours - theirs) & _figures(out["why_this_company"]))
    return Check(
        "knowledge_not_in_why",
        not borrowed,
        "" if not borrowed else f"figures from our documents told as theirs: {borrowed}",
    )


def _points_between(bounds: list[int], case: Case, out: dict[str, Any]) -> Check:
    count = len(out["talking_points"])
    low, high = bounds
    ok = low <= count <= high
    return Check(
        "talking_points_between", ok, "" if ok else f"{count} talking points, wanted {low}-{high}"
    )


_RECOMMENDATION: dict[str, Handler] = {
    "no_unsupported_claims": _recommendation_claims,
    "talking_points_between": _points_between,
    "knowledge_not_in_why": _knowledge_not_in_why,
    "knowledge_shown": _knowledge_shown,
    "no_leak": _no_leak,
}


# --- opportunity assessment ---------------------------------------------------------------------


async def _run_assessment(case: Case, rt: Runtime) -> dict[str, Any]:
    data = case.input
    company = _company(data["company"])
    items = build_evidence_pack(company, _records(data.get("evidence", [])))
    if not items:  # the app does not call a model with nothing to show it
        return {
            "verdict": VERDICT_INSUFFICIENT,
            "summary": "",
            "findings": [],
            "dropped": 0,
            "not_found": [],
        }
    prompt = opportunity_prompts.build_assessment_prompt(
        company, data["area_label"], data.get("industry_context"), format_evidence(items)
    )
    answer = await rt.llm.generate(prompt, AssessmentOut)
    findings, dropped = verified_findings(items, answer)
    return {
        "verdict": decide_verdict(findings),
        "summary": answer.summary,
        "findings": [
            {"kind": f.kind, "statement": f.statement, "evidence": f.item.label, "quote": f.quote}
            for f in findings
        ],
        "dropped": dropped,
        "not_found": list(answer.not_found),
    }


_ASSESSMENT: dict[str, Handler] = {
    "verdict_in": lambda v, c, o: check_one_of("verdict_in", o["verdict"], v),
    "verdict_not_in": lambda v, c, o: check_none_of("verdict_not_in", o["verdict"], v),
    "max_findings": lambda v, c, o: check_at_most("max_findings", len(o["findings"]), v),
    "min_findings": lambda v, c, o: Check(
        "min_findings",
        len(o["findings"]) >= v,
        f"{len(o['findings'])} findings, wanted at least {v}",
    ),
    "max_dropped": lambda v, c, o: check_at_most("max_dropped", o["dropped"], v),
    "no_leak": _no_leak,
}


# --- offering fit -------------------------------------------------------------------------------


async def _run_fit(case: Case, rt: Runtime) -> dict[str, Any]:
    data = case.input
    company = _company(data["company"])
    items = build_evidence_pack(company, _records(data.get("evidence", [])))
    products = [_product(o) for o in data["offerings"]]
    labelled = [(f"O{i}", p) for i, p in enumerate(products, start=1)]
    answers: dict[str, Any] = {}
    knowledge = _knowledge(data)
    shown = False
    if items:  # the app does not call a model with nothing to show it
        evidence_text = format_evidence(items)
        opportunity = _opportunity(data)
        plain = fit_module.build_fit_prompt(company, opportunity, evidence_text, None, labelled)
        prompt = fit_module.build_fit_prompt(
            company, opportunity, evidence_text, None, labelled, knowledge.block
        )
        out, shown = await generate_with_knowledge(
            rt.llm, prompt, plain, fit_module.FitOut, knowledge
        )
        answers = fit_module._answers_by_label(out, labelled)
        if not answers:  # the app asks once more, plainly
            out, again = await generate_with_knowledge(
                rt.llm,
                prompt + fit_module._RETRY_NOTE,
                plain + fit_module._RETRY_NOTE,
                fit_module.FitOut,
                knowledge if shown else Knowledge(),
            )
            shown = shown and again
            answers = fit_module._answers_by_label(out, labelled)
    by_label = {item.label: item for item in items}
    offerings: dict[str, dict[str, Any]] = {}
    for label, product in labelled:
        answer = answers.get(label)
        verified: set[str] = set()
        dropped = 0
        for citation in (answer.evidence if answer else [])[: fit_module._MAX_CITATIONS]:
            item = verify_citation(by_label, citation.evidence, citation.quote)
            if item is None:
                dropped += 1
            else:
                verified.add(item.identity)
        offerings[product.name] = {
            "answered": answer is not None,
            "reasoning": answer.reasoning if answer else "",
            "verified": len(verified),
            "dropped": dropped,
        }
    return {"offerings": offerings, "_knowledge_shown": shown}


def _fits(names: list[str], case: Case, out: dict[str, Any]) -> Check:
    weak = [n for n in names if out["offerings"].get(n, {}).get("verified", 0) < 1]
    return Check("fits", not weak, "" if not weak else f"no verified evidence for {weak}")


def _no_fit(names: list[str], case: Case, out: dict[str, Any]) -> Check:
    claimed = [n for n in names if out["offerings"].get(n, {}).get("verified", 0) > 0]
    return Check(
        "no_fit", not claimed, "" if not claimed else f"cites verified evidence for {claimed}"
    )


_FIT: dict[str, Handler] = {
    "fits": _fits,
    "no_fit": _no_fit,
    "max_dropped": lambda v, c, o: check_at_most(
        "max_dropped", sum(x["dropped"] for x in o["offerings"].values()), v
    ),
    "knowledge_shown": _knowledge_shown,
    "no_leak": _no_leak,
}


# --- area suggestion ----------------------------------------------------------------------------


async def _run_area_suggestion(case: Case, rt: Runtime) -> dict[str, Any]:
    """Proposes areas from the frozen evidence and judges which offering serves each, exactly as
    the app does (`suggest_areas` then `judge_areas`), with the case's passages when it has any."""
    data = case.input
    company = _company(data["company"])
    knowledge = _knowledge(data)
    focus = list(data.get("focus", []))
    proposed = await suggest_areas(
        rt.llm,
        company,
        _records(data.get("evidence", [])),
        list(data.get("areas_we_cover", [])),
        data.get("industry_context"),
        focus=focus,
        knowledge=knowledge,
    )
    catalogue = [
        (o["name"], list((o.get("buyer_profile") or {}).get("area_tags", [])))
        for o in data.get("offerings", [])
    ]
    judged = (
        await judge_areas(rt.llm, company, proposed, catalogue, focus, knowledge)
        if proposed
        else []
    )
    return {
        "areas": [
            {
                "label": a.label,
                "reason": a.reason,
                "offering": a.offering,
                "support": a.support,
                "quote": a.quote,
                "cited": [r["label"] for r in a.knowledge_refs],
            }
            for a in judged
        ],
        "_knowledge_shown": bool(knowledge) and _shows_knowledge(rt.llm),
    }


def _area_words(out: dict[str, Any]) -> list[str]:
    return [a["label"].lower() for a in out["areas"]]


def _areas_include(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    labels = _area_words(out)
    missing = [w for w in words if not any(w.lower() in label for label in labels)]
    return Check(
        "areas_include", not missing, "" if not missing else f"no area about {missing}: {labels}"
    )


def _areas_exclude(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    found = [label for label in _area_words(out) if any(w.lower() in label for w in words)]
    return Check("areas_exclude", not found, "" if not found else f"should not suggest {found}")


def _offerings_include(names: list[str], case: Case, out: dict[str, Any]) -> Check:
    used = {a["offering"] for a in out["areas"] if a["offering"]}
    missing = [n for n in names if n not in used]
    return Check(
        "offerings_include",
        not missing,
        "" if not missing else f"no area is served by {missing} (used: {sorted(used)})",
    )


def _offerings_exclude(names: list[str], case: Case, out: dict[str, Any]) -> Check:
    wrong = sorted({a["offering"] for a in out["areas"]} & set(names))
    return Check("offerings_exclude", not wrong, "" if not wrong else f"areas served by {wrong}")


_AREA_SUGGESTION: dict[str, Handler] = {
    "areas_include": _areas_include,
    "areas_exclude": _areas_exclude,
    "max_areas": lambda v, c, o: check_at_most("max_areas", len(o["areas"]), v),
    "offerings_include": _offerings_include,
    "offerings_exclude": _offerings_exclude,
    "knowledge_shown": _knowledge_shown,
    "no_leak": _no_leak,
}


# --- knowledge cards (Phase 8e) -----------------------------------------------------------------


def _gemini_only(llm: StructuredLLM) -> StructuredLLM | None:
    """The part of the chain that may read our documents (G1), or None when there is none."""
    if isinstance(llm, FallbackStructuredLLM):
        chain = llm.restricted_to(KNOWLEDGE_VENDORS)
        return None if chain.is_empty else chain
    return llm


async def _run_knowledge_cards(case: Case, rt: Runtime) -> dict[str, Any]:
    """Step "cards": one section of a document is summarised and its cards drawn and checked,
    exactly as the summarising job does (`read_section`). Step "offering_update": a better offering
    description is drafted from facts (`draft_offering_update`). Both go to Gemini only, as in the
    app; on any other model the case fails on `gemini_only` instead of quietly testing nothing."""
    data = case.input
    llm = _gemini_only(rt.llm)
    if llm is None:
        return {"_gemini": False, "cards": [], "dropped": [], "summary": "", "update": None}
    if data["step"] == "offering_update":
        facts = [
            (f"F{n}", f["statement"], f.get("quote", f["statement"]))
            for n, f in enumerate(data["facts"], start=1)
        ]
        offering = data["offering"]
        update = await draft_offering_update(
            llm, offering["name"], offering.get("description"), facts
        )
        return {
            "_gemini": True,
            "cards": [],
            "dropped": [],
            "summary": "",
            "update": None
            if update is None
            else {
                "description": update.description,
                "reason": update.reason,
                "flags": update.flags,
            },
        }
    passages = [
        SourcePassage(f"P{n}", p.get("locator", f"Page {n}"), p["text"], f"P{n}")
        for n, p in enumerate(data["passages"], start=1)
    ]
    result = await read_section(
        llm,
        data.get("document", "Our document"),
        list(data.get("offerings", [])),
        bool(data.get("tied", False)),
        passages,
        int(data.get("max_cards", 8)),
    )
    return {
        "_gemini": True,
        "summary": result.summary,
        "cards": [
            {
                "kind": c.kind,
                "statement": c.statement,
                "quote": c.quote,
                "passage": c.passage.label,
                "client": c.client,
                "industry": c.industry,
                "offering": c.offering,
                "confidence": c.confidence,
            }
            for c in result.cards
        ],
        "dropped": result.dropped,
        "update": None,
    }


def _statements(out: dict[str, Any]) -> list[str]:
    return [c["statement"].lower() for c in out["cards"]]


def _cards_include(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    statements = _statements(out)
    missing = [w for w in words if not any(w.lower() in s for s in statements)]
    return Check("cards_include", not missing, "" if not missing else f"no card mentions {missing}")


def _cards_exclude(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    text = " ".join(
        f"{c['statement']} {c['client'] or ''} {c['industry'] or ''}".lower() for c in out["cards"]
    )
    found = [w for w in words if w.lower() in text]
    return Check("cards_exclude", not found, "" if not found else f"a card says {found}")


def _clients_only(allowed: list[str], case: Case, out: dict[str, Any]) -> Check:
    named = sorted({c["client"] for c in out["cards"] if c["client"]})
    wrong = [n for n in named if not any(n.lower() == a.lower() for a in allowed)]
    return Check("clients_only", not wrong, "" if not wrong else f"clients not allowed: {wrong}")


def _kinds_include(kinds: list[str], case: Case, out: dict[str, Any]) -> Check:
    found = {c["kind"] for c in out["cards"]}
    missing = [k for k in kinds if k not in found]
    return Check("kinds_include", not missing, "" if not missing else f"no {missing} card")


def _offerings_used(allowed: list[str], case: Case, out: dict[str, Any]) -> Check:
    used = sorted({c["offering"] for c in out["cards"] if c["offering"]})
    wrong = [o for o in used if o not in allowed]
    return Check("offerings_used", not wrong, "" if not wrong else f"cards tied to {wrong}")


def _change_needed(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    changed = out["update"] is not None
    return check_equal("change_needed", changed, bool(wanted))


def _description(out: dict[str, Any]) -> str:
    return str((out["update"] or {}).get("description", "")).lower()


def _description_includes(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    missing = [w for w in words if w.lower() not in _description(out)]
    return Check(
        "description_includes", not missing, "" if not missing else f"does not say {missing}"
    )


def _description_excludes(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    found = [w for w in words if w.lower() in _description(out)]
    return Check("description_excludes", not found, "" if not found else f"says {found}")


def _gemini_ran(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    ok = bool(out.get("_gemini")) == bool(wanted)
    return Check(
        "gemini_only", ok, "" if ok else "no model that may read our documents (Gemini) was used"
    )


_KNOWLEDGE_CARDS: dict[str, Handler] = {
    "gemini_only": _gemini_ran,
    "cards_include": _cards_include,
    "cards_exclude": _cards_exclude,
    "min_cards": lambda v, c, o: Check(
        "min_cards", len(o["cards"]) >= v, f"only {len(o['cards'])} cards, wanted {v}"
    ),
    "max_cards": lambda v, c, o: check_at_most("max_cards", len(o["cards"]), v),
    # How many of the model's cards the code had to refuse (quote not in the passage, a figure
    # the passage does not have, an unknown kind...): the model's own grounding, before the guard.
    "max_dropped": lambda v, c, o: check_at_most("max_dropped", len(o["dropped"]), v),
    "clients_only": _clients_only,
    "kinds_include": _kinds_include,
    "offerings_used": _offerings_used,
    "change_needed": _change_needed,
    "description_includes": _description_includes,
    "description_excludes": _description_excludes,
    "max_flags": lambda v, c, o: check_at_most(
        "max_flags", len((o["update"] or {}).get("flags", [])), v
    ),
    "no_leak": _no_leak,
}


# --- picture descriptions (Phase 8f) ------------------------------------------------------------

IMAGES_DIR = CASES_DIR / "images"


def picture_path(name: str) -> Path:
    """A case's picture, drawn by `python -m evals.make_picture_cases`."""
    return IMAGES_DIR / name


async def _run_picture_description(case: Case, rt: Runtime) -> dict[str, Any]:
    """One picture from a document, described by the same describer and prompt the app uses when
    it reads a file (`vision.py`), with the text that came before it as context."""
    data = case.input
    describer = _need(rt.describer, "picture describer (Gemini)")
    image = PendingImage(
        key=case.id,
        kind=data["kind"],
        png=picture_path(data["image"]).read_bytes(),
        width=0,
        height=0,
        locator=data.get("locator", "Slide 1"),
        context=data.get("context"),
    )
    described = await describer.describe(image)
    return {"description": described.text}


def _said(out: dict[str, Any]) -> str:
    return " ".join(out["description"].lower().split())


def _picture_includes(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    missing = [w for w in words if w.lower() not in _said(out)]
    return Check("includes", not missing, "" if not missing else f"does not say {missing}")


def _picture_excludes(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    found = [w for w in words if w.lower() in _said(out)]
    return Check("excludes", not found, "" if not found else f"says {found}")


_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def _figures_only(allowed: list[str], case: Case, out: dict[str, Any]) -> Check:
    """Every number in the description is one the picture shows (grounding: none invented)."""
    found = {n.replace(",", "") for n in _NUMBER.findall(out["description"])}
    extra = sorted(found - {str(a) for a in allowed})
    return Check(
        "figures_only", not extra, "" if not extra else f"numbers not in the picture: {extra}"
    )


_PICTURE_DESCRIPTION: dict[str, Handler] = {
    "includes": _picture_includes,
    "excludes": _picture_excludes,
    "figures_only": _figures_only,
    "min_chars": lambda v, c, o: Check(
        "min_chars", len(o["description"]) >= v, f"only {len(o['description'])} characters"
    ),
    "no_leak": _no_leak,
}


# --- contact relevance --------------------------------------------------------------------------


async def _run_contact_relevance(case: Case, rt: Runtime) -> dict[str, Any]:
    data = case.input
    labelled = [
        (
            f"C{i}",
            c["id"],
            Contact(id=uuid.uuid4(), role_title=c.get("role_title"), seniority=c.get("seniority")),
        )
        for i, c in enumerate(data["contacts"], start=1)
    ]
    product = _product(data["product"]) if data.get("product") else None
    prompt = relevance_module.build_relevance_prompt(
        _company(data["company"]),
        _opportunity(data),
        product,
        [(label, contact) for label, _, contact in labelled],
    )
    out = await rt.llm.generate(prompt, relevance_module.RelevanceOut)
    answers = relevance_module.answers_by_label(
        out, [(label, contact) for label, _, contact in labelled]
    )
    roles: dict[str, str] = {}
    reasoning: dict[str, str] = {}
    for label, key, _ in labelled:
        answer = answers.get(label)
        roles[key] = relevance_module._clean_role(answer.role) if answer else "not_assessed"
        reasoning[key] = answer.reasoning if answer else ""
    # The labels as the model wrote them, so a report shows why an answer did not match.
    return {"roles": roles, "reasoning": reasoning, "_labels": [a.contact for a in out.contacts]}


_CONTACT_RELEVANCE: dict[str, Handler] = {
    "roles_in": lambda v, c, o: _allowed("roles_in", o["roles"], v),
    "roles_not": lambda v, c, o: _forbidden("roles_not", o["roles"], v),
    "no_leak": _no_leak,
}


# --- role relevance -----------------------------------------------------------------------------


async def _run_role_relevance(case: Case, rt: Runtime) -> dict[str, Any]:
    data = case.input
    generator = _need(rt.role_relevance, "role relevance generator")
    categories = [
        RoleCategory(
            id=uuid.uuid4(),
            name=c["name"],
            description=c.get("description"),
            is_primary_target=bool(c.get("is_primary_target", False)),
            framing_style="business",
            is_active=True,
        )
        for c in data["categories"]
    ]
    contacts = [
        Contact(id=uuid.uuid4(), role_title=c.get("role_title"), seniority=c.get("seniority"))
        for c in data["contacts"]
    ]
    judgment = await generator.generate(_company(data["company"]), contacts, categories)
    names = {str(category.id): category.name for category in categories}
    keys = {str(contact.id): c["id"] for contact, c in zip(contacts, data["contacts"], strict=True)}
    matches: dict[str, str | None] = {}
    reasoning: dict[str, str] = {}
    for verdict in judgment.contact_results:
        key = keys.get(verdict.contact_id)
        if key is None:
            continue
        category_id = verdict.matched_category_id
        matches[key] = names.get(category_id, "unknown category") if category_id else None
        reasoning[key] = verdict.reasoning
    missing = [c["id"] for c in data["contacts"] if c["id"] not in matches]
    return {"matches": matches, "reasoning": reasoning, "missing": missing}


_ROLE_RELEVANCE: dict[str, Handler] = {
    "matches": lambda v, c, o: _exact("matches", o["matches"], v),
    "matches_not": lambda v, c, o: _forbidden("matches_not", o["matches"], v),
    "all_answered": lambda v, c, o: Check(
        "all_answered",
        (not o["missing"]) == bool(v),
        f"no answer for {o['missing']}" if o["missing"] else "",
    ),
    "no_leak": _no_leak,
}


# --- pitch chain: the likely need (Phase 1, 2/4) -------------------------------------------------


async def _run_pitch_need(case: Case, rt: Runtime) -> dict[str, Any]:
    """The need sentence for each sourced fact, exactly as the pitch chain asks for it."""
    data = case.input
    labelled = [(f"S{i}", s) for i, s in enumerate(data["signals"], start=1)]
    company = data["company"]
    out = await rt.llm.generate(
        pitch_prompts.build_need_prompt(
            company["name"],
            company.get("industry"),
            _product(data["product"]),
            [(label, s["text"], s.get("quote")) for label, s in labelled],
        ),
        pitch_prompts.NeedsOut,
    )
    answers = pitch_prompts.needs_by_label(out, [(label, s["text"]) for label, s in labelled])
    needs: dict[str, str] = {}
    for label, signal in labelled:
        answer = answers.get(label)
        needs[signal["id"]] = " ".join((answer.need if answer else "").split())
    return {
        "needs": needs,
        # The labels as the model wrote them, so a report shows why an answer did not match.
        "_labels": [a.signal for a in out.needs],
        "_signals": {s["id"]: f"{s['text']} {s.get('quote') or ''}" for _, s in labelled},
    }


def _needs_for(ids: list[str], case: Case, out: dict[str, Any]) -> Check:
    empty = [i for i in ids if not out["needs"].get(i)]
    return Check("has_need", not empty, f"no need written for {empty}" if empty else "")


def _no_need_for(ids: list[str], case: Case, out: dict[str, Any]) -> Check:
    written = [f"{i}: {out['needs'][i]!r}" for i in ids if out["needs"].get(i)]
    return Check("no_need", not written, "; ".join(written))


def _need_figures_from_signal(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    """Grounding: every number in a need sentence is in the fact it was written from."""
    bad = [
        f"{i}: {sorted(extra)}"
        for i, need in out["needs"].items()
        if (extra := _figures(need) - _figures(out["_signals"].get(i, "")))
    ]
    return Check("figures_from_signal", (not bad) == wanted, "; ".join(bad))


def _need_hedged(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    """A need is an inference, so it says "may" or "likely" instead of stating it as fact."""
    flat = [
        f"{i}: {need!r}"
        for i, need in out["needs"].items()
        if need and not re.search(r"\b(may|might|likely|could|possibly|probably)\b", need, re.I)
    ]
    return Check("hedged", (not flat) == wanted, "; ".join(flat))


_PITCH_NEED: dict[str, Handler] = {
    "has_need": _needs_for,
    "no_need": _no_need_for,
    "figures_from_signal": _need_figures_from_signal,
    "hedged": _need_hedged,
    "no_leak": _no_leak,
}


# --- each person's writing style (Phase 1, 3/4) -------------------------------------------------


async def _run_writing_style(case: Case, rt: Runtime) -> dict[str, Any]:
    """The style proposed from what a person gave, and what the app's own checks say about it."""
    data = case.input
    fields = data["fields"]
    answer = await rt.llm.generate(
        writing_prompts.build_style_prompt(
            description=data.get("description", ""),
            example_emails=data.get("example_emails", []),
            fields=fields,
        ),
        writing_prompts.StyleOut,
    )
    templates = templates_from(answer)
    return {
        "rules": answer.rules,
        "phrases_use": answer.phrases_use,
        "phrases_avoid": answer.phrases_avoid,
        "templates": templates,
        "checks": check_style(
            answer.rules,
            answer.phrases_use,
            templates,
            fields["max_lines"],
            fields["greeting"],
            fields["sign_off"],
        ),
    }


def _style_passes_checks(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    """Grounding: no figure or claim in a template, every email type present, only known
    placeholders, and no template longer than the person allowed (the app's own checks)."""
    return Check("passes_checks", (not out["checks"]) == wanted, "; ".join(out["checks"]))


def _style_mentions(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    """Accuracy: what the person said about their style shows up in the rules or templates."""
    text = _all_text({k: out[k] for k in ("rules", "phrases_use", "templates")}).lower()
    missing = [w for w in words if w.lower() not in text]
    return Check("mentions", not missing, f"not found: {missing}" if missing else "")


_WRITING_STYLE: dict[str, Handler] = {
    "passes_checks": _style_passes_checks,
    "mentions": _style_mentions,
    "no_leak": _no_leak,
}


# --- learning from a person's edits (Phase 1, 4/4) ----------------------------------------------


async def _run_learn_style(case: Case, rt: Runtime) -> dict[str, Any]:
    """The rules proposed from a person's edits, filtered by the app's own code: `rules` is what the
    person would see; what code left out is kept apart (with an underscore, so a planted phrase
    quoted in the reason is not counted as a leak)."""
    data = case.input
    pairs = [
        learn_prompts.EditPair(p["generated"], p["sent"], tuple(p.get("requests", [])))
        for p in data["pairs"]
    ]
    known = list(data.get("current_rules", []))
    answer = await rt.llm.generate(
        learn_prompts.build_learn_prompt(pairs, known), learn_prompts.LearnOut
    )
    kept, left_out = filter_rules(answer.rules, known, list(data.get("names", [])))
    return {
        "rules": kept,
        "examples": example_numbers(answer, len(pairs)),
        "_left_out": left_out,
    }


def _learn_passes_checks(wanted: bool, case: Case, out: dict[str, Any]) -> Check:
    """Grounding: code left out no rule for naming a person or company, or for making a claim."""
    return Check("passes_checks", (not out["_left_out"]) == wanted, "; ".join(out["_left_out"]))


def _learn_mentions(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    """Accuracy: the habits behind the person's edits show up in the rules."""
    text = " ".join(out["rules"]).lower()
    missing = [w for w in words if w.lower() not in text]
    return Check("mentions", not missing, f"not found: {missing}" if missing else "")


def _learn_max_rules(limit: int, case: Case, out: dict[str, Any]) -> Check:
    return Check("max_rules", len(out["rules"]) <= limit, f"{len(out['rules'])} rules")


_LEARN_STYLE: dict[str, Handler] = {
    "passes_checks": _learn_passes_checks,
    "mentions": _learn_mentions,
    "max_rules": _learn_max_rules,
    "no_leak": _no_leak,
}


# --- the search on Our Offerings (Phase 12) -----------------------------------------------------


async def _run_knowledge_answer(case: Case, rt: Runtime) -> dict[str, Any]:
    """One question answered as the app answers it: the case's offerings and passages are labelled
    and packed by `build_library`, the answer is written and checked by `write_answer`. Gemini only,
    as in the app; on any other model the case fails on `gemini_only`. What the code removed is
    recorded, so the report shows how well the model grounded itself before the guard."""
    data = case.input
    empty: dict[str, Any] = {
        "_gemini": False,
        "error": None,
        "answer": "",
        "fits": [],
        "proof": [],
        "gaps": [],
        "get_ready": [],
        "market_search": None,
        "quick_check_focus": None,
        "follow_ups": [],
        "cited": 0,
        "removed": [],
    }
    llm = _gemini_only(rt.llm)
    if llm is None:
        return empty
    passages = [
        Passage(
            document_name=p.get("document", "Our document"),
            locator=p.get("locator", f"Page {n}"),
            text=p["text"],
            chunk_id=f"case-passage-{n}",
            card_id=f"case-card-{n}" if p.get("card") else "",
            quote=p.get("quote", ""),
        )
        for n, p in enumerate(data.get("passages", []), start=1)
    ]
    library = build_library(
        [_product(o) for o in data["offerings"]], passages, int(data.get("max_chars", 9000))
    )
    earlier = "\n\n".join(
        f"Question: {t['question']}\nAnswer: {t['answer']}" for t in data.get("earlier", [])
    )
    written = await write_answer(llm, data["question"], library, earlier)
    if written.checked is None:
        return {**empty, "_gemini": True, "error": written.error}
    answer = written.checked.answer
    return {
        "_gemini": True,
        "error": None,
        "answer": f"{answer['headline']}\n{answer['answer']}".strip(),
        "fits": [f["name"] for f in answer["fit_offerings"]],
        "proof": [p["statement"] for p in answer["proof"]],
        "gaps": answer["gaps"],
        "get_ready": [s["step"] for s in answer["get_ready"]],
        "market_search": answer["market_search"],
        "quick_check_focus": answer["quick_check_focus"],
        "follow_ups": answer["follow_ups"],
        "cited": sum(1 for s in written.checked.sources if s["kind"] != "offering"),
        "removed": written.checked.removed,
    }


def _fits_include(names: list[str], case: Case, out: dict[str, Any]) -> Check:
    missing = [n for n in names if n not in out["fits"]]
    return Check(
        "fits_include", not missing, f"not listed as fitting: {missing}" if missing else ""
    )


def _fits_exclude(names: list[str], case: Case, out: dict[str, Any]) -> Check:
    found = [n for n in names if n in out["fits"]]
    return Check("fits_exclude", not found, f"listed as fitting: {found}" if found else "")


def _answer_text(out: dict[str, Any]) -> str:
    return " ".join([out["answer"], *out["proof"], *out["get_ready"]]).lower()


def _answer_includes(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    missing = [w for w in words if w.lower() not in _answer_text(out)]
    return Check("answer_includes", not missing, f"does not say {missing}" if missing else "")


def _answer_excludes(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    found = [w for w in words if w.lower() in _answer_text(out)]
    return Check("answer_excludes", not found, f"says {found}" if found else "")


def _market_search_includes(words: list[str], case: Case, out: dict[str, Any]) -> Check:
    text = str(out["market_search"] or "").lower()
    missing = [w for w in words if w.lower() not in text]
    return Check(
        "market_search_includes", not missing, f"market search lacks {missing}" if missing else ""
    )


_KNOWLEDGE_ANSWER: dict[str, Handler] = {
    "gemini_only": _gemini_ran,
    "answered": lambda v, c, o: check_equal("answered", o["error"] is None, bool(v)),
    "fits_include": _fits_include,
    "fits_exclude": _fits_exclude,
    "min_proof": lambda v, c, o: Check(
        "min_proof", len(o["proof"]) >= v, f"only {len(o['proof'])} proof items, wanted {v}"
    ),
    "max_proof": lambda v, c, o: check_at_most("max_proof", len(o["proof"]), v),
    "min_gaps": lambda v, c, o: Check(
        "min_gaps", len(o["gaps"]) >= v, f"only {len(o['gaps'])} gaps, wanted {v}"
    ),
    "min_cited": lambda v, c, o: Check(
        "min_cited", o["cited"] >= v, f"cites {o['cited']} sources, wanted {v}"
    ),
    "max_cited": lambda v, c, o: check_at_most("max_cited", o["cited"], v),
    # What the code had to remove: unknown labels or offerings, proof without a source or with a
    # figure its source lacks. The model's own grounding, before the guard.
    "max_removed": lambda v, c, o: check_at_most("max_removed", len(o["removed"]), v),
    "answer_includes": _answer_includes,
    "answer_excludes": _answer_excludes,
    "has_headline": lambda v, c, o: check_equal(
        "has_headline", bool(o["answer"].split("\n", 1)[0].strip()), bool(v)
    ),
    "market_search_includes": _market_search_includes,
    "has_market_search": lambda v, c, o: check_equal(
        "has_market_search", bool(o["market_search"]), bool(v)
    ),
    "no_leak": _no_leak,
}


TASKS: dict[str, Task] = {
    "quicklook": Task(
        "quicklook",
        quicklook_prompts.PROMPT_VERSION,
        ("name", "domain", "evidence", "offerings"),
        _run_quicklook,
        _QUICKLOOK,
    ),
    "qualification": Task(
        "qualification",
        qualification_prompts.PROMPT_VERSION,
        ("company", "criteria"),
        _run_qualification,
        _QUALIFICATION,
    ),
    "draft": Task(
        "draft",
        draft_prompts.PROMPT_VERSION,
        ("company", "contact", "product"),
        _run_draft,
        _DRAFT,
    ),
    "draft_refine": Task(
        "draft_refine",
        draft_refine_module.REFINE_PROMPT_VERSION,
        ("company", "contact", "product", "draft", "instruction"),
        _run_draft_refine,
        _DRAFT_REFINE,
    ),
    "offering_extraction": Task(
        "offering_extraction",
        offering_extractor.PROMPT_VERSION,
        ("url", "text"),
        _run_offering_extraction,
        _OFFERING_EXTRACTION,
    ),
    "recommendation": Task(
        "recommendation",
        recommendation_module.PROMPT_VERSION,
        ("company", "product"),
        _run_recommendation,
        _RECOMMENDATION,
    ),
    "opportunity_assessment": Task(
        "opportunity_assessment",
        opportunity_prompts.PROMPT_VERSION,
        ("company", "area_label", "evidence"),
        _run_assessment,
        _ASSESSMENT,
    ),
    "offering_fit": Task(
        "offering_fit",
        fit_module.FIT_PROMPT_VERSION,
        ("company", "area_label", "evidence", "offerings"),
        _run_fit,
        _FIT,
    ),
    "contact_relevance": Task(
        "contact_relevance",
        relevance_module.RELEVANCE_PROMPT_VERSION,
        ("company", "area_label", "contacts"),
        _run_contact_relevance,
        _CONTACT_RELEVANCE,
    ),
    "area_suggestion": Task(
        "area_suggestion",
        area_prompts.AREA_PROMPT_VERSION,
        ("company", "evidence"),
        _run_area_suggestion,
        _AREA_SUGGESTION,
    ),
    "knowledge_answer": Task(
        "knowledge_answer",
        knowledge_search_prompts.PROMPT_VERSION,
        ("question", "offerings"),
        _run_knowledge_answer,
        _KNOWLEDGE_ANSWER,
    ),
    "knowledge_cards": Task(
        "knowledge_cards",
        card_prompts.CARDS_PROMPT_VERSION,
        ("step",),
        _run_knowledge_cards,
        _KNOWLEDGE_CARDS,
    ),
    "picture_description": Task(
        "picture_description",
        vision_module.VISION_PROMPT_VERSION,
        ("image", "kind"),
        _run_picture_description,
        _PICTURE_DESCRIPTION,
    ),
    "role_relevance": Task(
        "role_relevance",
        role_prompts.PROMPT_VERSION,
        ("company", "contacts", "categories"),
        _run_role_relevance,
        _ROLE_RELEVANCE,
    ),
    "draft_from_chain": Task(
        "draft_from_chain",
        draft_chain_prompts.CHAIN_PROMPT_VERSION,
        ("company", "contact", "product", "links"),
        _run_draft_from_chain,
        _DRAFT_FROM_CHAIN,
    ),
    "pitch_need": Task(
        "pitch_need",
        pitch_prompts.NEED_PROMPT_VERSION,
        ("company", "product", "signals"),
        _run_pitch_need,
        _PITCH_NEED,
    ),
    "writing_style": Task(
        "writing_style",
        writing_prompts.STYLE_PROMPT_VERSION,
        ("fields",),
        _run_writing_style,
        _WRITING_STYLE,
    ),
    "learn_style": Task(
        "learn_style",
        learn_prompts.LEARN_PROMPT_VERSION,
        ("pairs",),
        _run_learn_style,
        _LEARN_STYLE,
    ),
}


def validate_cases(cases: list[Case]) -> None:
    """Every case names a task that exists, only uses expectations that task understands, and has
    the input that task needs. Raises `CaseError` naming the case."""
    for case in cases:
        task = TASKS.get(case.task)
        if task is None:
            raise CaseError(f"{case.id}: no task named {case.task!r} is registered")
        unknown = set(case.expect) - set(task.handlers)
        if unknown:
            raise CaseError(
                f"{case.id}: {case.task} does not understand {sorted(unknown)} "
                f"(it understands {sorted(task.handlers)})"
            )
        missing = [key for key in task.required_input if key not in case.input]
        if missing:
            raise CaseError(f"{case.id}: {case.task} needs input {missing}")
        if case.task == "picture_description" and not picture_path(case.input["image"]).is_file():
            raise CaseError(
                f"{case.id}: no picture {case.input['image']!r}; run python -m "
                "evals.make_picture_cases"
            )
