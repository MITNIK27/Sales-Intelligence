"""The one model step in a pitch chain: for each candidate signal, one short sentence saying what
need it suggests that the offering meets. Everything else in the chain is chosen by code.

The model sees company facts, the offering and its buyer problems; never a person's name or
contact details, and never a passage from our uploaded documents (proof is picked by code and is
not part of this prompt), so any configured vendor may answer it."""

from pydantic import BaseModel

from app.modules.llm.labels import by_label
from app.modules.llm.untrusted import untrusted_aware, wrap_untrusted
from app.modules.products.models import Product

NEED_PROMPT_VERSION = "v1"
MAX_NEED_CHARS = 240


class NeedOut(BaseModel):
    signal: str  # label such as S2
    need: str  # one sentence; empty when the signal suggests no need this offering meets
    problem: str | None = None  # which of the offering's buyer problems it matches, if any


class NeedsOut(BaseModel):
    needs: list[NeedOut] = []


def needs_by_label(out: NeedsOut, items: list[tuple[str, str | None]]) -> dict[str, NeedOut]:
    """Each need under its item's label (S1, S2), however the model wrote the label, or by the
    item's text when it wrote the text instead. `items` are (label, what was found)."""
    return by_label(out.needs, lambda a: a.signal, "S", items)


@untrusted_aware
def build_need_prompt(
    company_name: str,
    industry: str | None,
    product: Product,
    signals: list[tuple[str, str, str | None]],
) -> str:
    """`signals` are (label, what was found, the exact quote it rests on)."""
    profile = product.buyer_profile or {}
    problems = profile.get("problems") or []
    listed = "\n".join(
        f"[{label}] {text}" + (f'\n    quote: "{quote}"' if quote and quote != text else "")
        for label, text, quote in signals
    )
    return f"""A salesperson at our company is preparing to write to someone at {company_name} \
(industry: {industry or "unknown"}). Before writing, they want the reasoning: what did we see, and \
what need does it suggest that our offering meets?

Our offering: {product.name} ({product.kind})
What it does: {product.description or "not described"}
Problems it solves for buyers: {"; ".join(problems) if problems else "not listed"}

What we found about the company (each one is sourced):
{wrap_untrusted(listed, "company facts")}

For EACH item, write one sentence (at most 30 words) naming the likely need it suggests that this \
offering meets. Rules:
- Base the sentence only on that item. Do not add numbers, names, dates or events it does not \
contain.
- Say "may" or "likely": it is an inference, not a fact about the company.
- Say what the need is, not how to pitch it. No product names, no sales language.
- If the item suggests no need this offering meets, return an empty need for it.
- If the need matches one of the problems listed above, give that problem's exact words.

Return the item's label, the need sentence and the matching problem (or nothing)."""
