"""Today's built-in style, in plain words: how an email is written for someone when neither they nor
the team has an approved style. Shown on the "Team default" page, so a manager sees what the team's
emails follow today and can start the team's default from it.

It describes `draft/chain_prompts.py::build_chain_draft_prompt` with no style, and the closing and
next-step rules it takes from `draft/prompts.py`. The length and the clichés are read from that
module; `tests/unit/test_built_in_style.py` checks that the rest still matches the prompt text.
Nothing here is sent to a model."""

from dataclasses import dataclass
from typing import Final, Literal

from app.modules.draft.chain_prompts import BUILT_IN_MAX_LINES, CLICHES
from app.modules.draft.models import (
    DRAFT_TYPE_FIRST_TOUCH,
    DRAFT_TYPE_FOLLOW_UP,
    DRAFT_TYPE_FOLLOW_UP_2,
    DRAFT_TYPE_FOLLOW_UP_3,
)
from app.modules.products.models import KIND_PRODUCT, KIND_SERVICE


@dataclass(frozen=True)
class BuiltInStyle:
    max_lines: int
    greeting: str
    sign_off: str
    tone: str
    shape: list[str]
    rules: list[str]
    avoid: list[str]
    closings: dict[str, str]
    next_step: dict[str, str]


SHAPE = [
    "Open on the signal: one specific line about what the company did or said. Never open with "
    "filler or with who we are.",
    "Connect it to the likely need in one line: said plainly when our research backs it, "
    "suggested when it is our inference.",
    "Name our offering once, as what we do about that need, in plain business words.",
    "Cite the proof in one line, as the source says it, without changing any figure.",
    "End on the approved ask.",
]

RULES = [
    f'At most {BUILT_IN_MAX_LINES} lines in the body. No bullet points, no "problem" or '
    '"solution" labels.',
    "Only facts from the approved pitch: no other figure, name, date, event or client.",
    "Written from the buyer's side: what they get and what happens next, in plain business "
    "language.",
    "Business wording for business roles (results, time and cost saved); technical wording for "
    "technical roles (concrete outcomes and measures).",
    "Subject: short and specific, naming the signal.",
]

CLOSINGS = {
    DRAFT_TYPE_FIRST_TOUCH: "One soft, low-friction ask for the next step. Never points to "
    "someone else.",
    DRAFT_TYPE_FOLLOW_UP: "Leads with something new; one light ask tied to it, or an offer to "
    "share a short summary.",
    DRAFT_TYPE_FOLLOW_UP_2: "One soft ask, with a courteous way out: who on their team would be "
    "the right person.",
    DRAFT_TYPE_FOLLOW_UP_3: "The last note: leaves the door open, asks once who the right person "
    "is, and says no reply is needed.",
}

NEXT_STEP = {
    KIND_SERVICE: "A short conversation about their situation. No demo, no feature list.",
    KIND_PRODUCT: "A short walkthrough or demo.",
}


def built_in_style() -> BuiltInStyle:
    return BuiltInStyle(
        max_lines=BUILT_IN_MAX_LINES,
        greeting="The person's first name only; no greeting word is fixed",
        sign_off="None fixed",
        tone="Follows the person's role: business or technical. Never pushy, hard or guilt-driven.",
        shape=list(SHAPE),
        rules=list(RULES),
        avoid=list(CLICHES),
        closings=dict(CLOSINGS),
        next_step=dict(NEXT_STEP),
    )


def starter_description() -> str:
    """The built-in style as the words a manager would type, to start the team's default from it.
    The model turns it into rules and templates like any other description, and a person approves
    the result before it is used."""
    style = built_in_style()
    lines = [
        "How our emails are written today:",
        *[f"- {line}" for line in style.shape],
        *[f"- {line}" for line in style.rules],
        "- Never use clichés such as " + ", ".join(f'"{c}"' for c in style.avoid) + ".",
        "- Close softly; never pushy, hard or guilt-driven. Only from the second follow-up, ask "
        "who would be the right person if it is not theirs to look at.",
    ]
    return "\n".join(lines)


STARTER_TONE: Final[Literal["plain"]] = "plain"
STARTER_GREETING = "Hi"
STARTER_ASK = "A short conversation (a short walkthrough or demo for a product)"
