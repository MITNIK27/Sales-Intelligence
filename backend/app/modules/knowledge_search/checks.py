"""Checking an answer before anyone sees it (G3: every claim traces to evidence).

The model is told the rules; this code enforces them, so a careless or manipulated answer cannot
show a source we never gave it, an offering we do not sell, or proof with a figure its source does
not contain:
- a label ([K3], [O2]) that was not in the prompt is removed wherever it appears;
- an offering that fits must be one of the offerings listed in the prompt;
- proof without a valid source is dropped, and so is proof with a figure none of its sources
  contain;
- lists are capped and text is trimmed to sensible lengths.

What is kept is turned into plain data: the answer, and a copy of every source it cites, numbered
in the order they are first cited, so the screen can show [1], [2]... and the answer can be shown
exactly as it was later."""

import re
from dataclasses import dataclass, field
from typing import Any

from app.modules.documents.cards import unsupported_figures
from app.modules.knowledge_search.prompts import (
    MAX_FIT,
    MAX_FOLLOW_UPS,
    MAX_GAPS,
    MAX_PROOF,
    MAX_STEPS,
    KnowledgeAnswerOut,
)

KIND_CARD = "card"
KIND_PASSAGE = "passage"
KIND_OFFERING = "offering"

ANSWER_CHARS = 3000
HEADLINE_CHARS = 300
ITEM_CHARS = 400
FOLLOW_UP_CHARS = 200
MARKET_SEARCH_CHARS = 300
FOCUS_CHARS = 200  # the Quick Check API's limit on an area to research
SOURCE_TEXT_CHARS = 900

# A group of labels in square brackets: [K1], [K1, K2], [O3; K4].
_GROUP = re.compile(r"\[\s*([KO]\d+(?:\s*[,;]\s*[KO]\d+)*)\s*\]")
_LABEL = re.compile(r"[KO]\d+")


class EmptyAnswerError(ValueError):
    """Nothing usable was left after checking."""


@dataclass(frozen=True)
class Source:
    """Something the model was shown, under its label: a knowledge card, a passage from a document,
    or one of our offerings."""

    label: str
    kind: str
    title: str  # the document's or the offering's name
    text: str  # the passage, the card's fact, or the offering's description
    locator: str = ""
    quote: str = ""  # for a card: the words of the passage it was checked against
    document_id: str = ""
    version: int = 0
    product_id: str = ""

    def evidence(self) -> str:
        return f"{self.text} {self.quote}"

    def copy(self, number: int | None) -> dict[str, Any]:
        text = " ".join(self.text.split())
        if len(text) > SOURCE_TEXT_CHARS:
            text = text[:SOURCE_TEXT_CHARS].rsplit(" ", 1)[0] + " ..."
        return {
            "label": self.label,
            "number": number,
            "kind": self.kind,
            "title": self.title,
            "text": text,
            "locator": self.locator,
            "quote": self.quote,
            "document_id": self.document_id or None,
            "version": self.version or None,
            "product_id": self.product_id or None,
        }


@dataclass
class Checked:
    answer: dict[str, Any]
    sources: list[dict[str, Any]]
    removed: list[str] = field(default_factory=list)  # what was dropped, for the log


def _trim(text: str | None, limit: int) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rsplit(" ", 1)[0] + " ..."


def _known(labels: list[str], sources: dict[str, Source], kind_prefix: str = "K") -> list[str]:
    out: list[str] = []
    for raw in labels:
        label = raw.strip().strip("[]").upper()
        if label.startswith(kind_prefix) and label in sources and label not in out:
            out.append(label)
    return out


def clean_labels(text: str, sources: dict[str, Source]) -> str:
    """The text with every bracketed label it may not cite removed, and groups written one label
    per bracket ([K1, K9] becomes [K1] when K9 was never shown)."""

    def keep(match: re.Match[str]) -> str:
        labels = [x for x in _LABEL.findall(match.group(1)) if x in sources]
        return "".join(f"[{x}]" for x in dict.fromkeys(labels))

    cleaned = _GROUP.sub(keep, text)
    # tidy the spaces a removed label leaves behind
    cleaned = re.sub(r"[ \t]+([.,;:!?])", r"\1", cleaned)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def labels_in(text: str) -> list[str]:
    return [x for group in _GROUP.findall(text) for x in _LABEL.findall(group)]


def check_answer(raw: KnowledgeAnswerOut, sources: dict[str, Source]) -> Checked:
    removed: list[str] = []

    headline = _trim(clean_labels(raw.headline or "", sources), HEADLINE_CHARS)
    answer_text = clean_labels(raw.answer or "", sources)
    if len(answer_text) > ANSWER_CHARS:
        answer_text = answer_text[:ANSWER_CHARS].rsplit(" ", 1)[0] + " ..."
    if not answer_text and not headline:
        raise EmptyAnswerError("the answer was empty")

    fit: list[dict[str, Any]] = []
    for item in raw.fit_offerings:
        label = item.offering.strip().strip("[]").upper()
        source = sources.get(label)
        if source is None or source.kind != KIND_OFFERING:
            removed.append(f"offering {item.offering!r} was not in the list")
            continue
        if any(f["label"] == label for f in fit) or len(fit) >= MAX_FIT:
            continue
        why = _trim(clean_labels(item.why, sources), ITEM_CHARS)
        if not why:
            removed.append(f"offering {label} had no reason")
            continue
        fit.append(
            {
                "label": label,
                "product_id": source.product_id,
                "name": source.title,
                "why": why,
                "sources": _known(item.sources, sources),
            }
        )

    proof: list[dict[str, Any]] = []
    for proof_item in raw.proof:
        cited = _known(proof_item.sources, sources)
        statement = _trim(clean_labels(proof_item.statement, sources), ITEM_CHARS)
        if not statement:
            continue
        if not cited:
            removed.append(f"proof without a source: {statement[:60]!r}")
            continue
        figures = unsupported_figures(
            statement, " ".join(sources[label].evidence() for label in cited)
        )
        if figures:
            removed.append(f"proof with figures not in its source ({', '.join(figures)})")
            continue
        if len(proof) >= MAX_PROOF:
            continue
        proof.append(
            {
                "statement": statement,
                "client": _trim(proof_item.client, 120) or None,
                "industry": _trim(proof_item.industry, 120) or None,
                "sources": cited,
            }
        )

    steps = [
        {
            "step": _trim(clean_labels(item.step, sources), ITEM_CHARS),
            "sources": _known(item.sources, sources),
        }
        for item in raw.get_ready
        if _trim(item.step, ITEM_CHARS)
    ][:MAX_STEPS]
    gaps = [g for g in (_trim(x, ITEM_CHARS) for x in raw.gaps) if g][:MAX_GAPS]
    follow_ups = [f for f in (_trim(x, FOLLOW_UP_CHARS) for x in raw.follow_ups) if f][
        :MAX_FOLLOW_UPS
    ]

    answer = {
        "headline": headline,
        "answer": answer_text,
        "fit_offerings": fit,
        "proof": proof,
        "gaps": gaps,
        "get_ready": steps,
        "market_search": _trim(raw.market_search, MARKET_SEARCH_CHARS) or None,
        "quick_check_focus": _trim(raw.quick_check_focus, FOCUS_CHARS) or None,
        "follow_ups": follow_ups,
    }
    return Checked(answer=answer, sources=cited_sources(answer, sources), removed=removed)


def cited_sources(answer: dict[str, Any], sources: dict[str, Source]) -> list[dict[str, Any]]:
    """Copies of the sources the answer cites, in the order first cited. Passages and cards are
    numbered 1, 2, ...; offerings are shown by name, so they get no number."""
    order: list[str] = []

    def add(labels: list[str]) -> None:
        for label in labels:
            if label in sources and label not in order:
                order.append(label)

    add(labels_in(answer.get("headline", "")))
    add(labels_in(answer["answer"]))
    for item in answer["fit_offerings"]:
        add([item["label"], *item["sources"], *labels_in(item["why"])])
    for item in answer["proof"]:
        add([*item["sources"], *labels_in(item["statement"])])
    for item in answer["get_ready"]:
        add([*item["sources"], *labels_in(item["step"])])

    out: list[dict[str, Any]] = []
    number = 0
    for label in order:
        source = sources[label]
        if source.kind == KIND_OFFERING:
            out.append(source.copy(None))
        else:
            number += 1
            out.append(source.copy(number))
    return out


def found_sources(sources: dict[str, Source]) -> list[dict[str, Any]]:
    """Copies of every passage and card that was found, numbered, for when no answer could be
    written: the person still sees what matched."""
    found = [s for s in sources.values() if s.kind != KIND_OFFERING]
    return [source.copy(i) for i, source in enumerate(found, start=1)]
