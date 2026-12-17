# ADR 0019: Each person's writing style, proposed by the model and approved by the person

**Status:** accepted
**Date:** 2026-12-11

## Context

Every email from the app was written in one house style: fixed examples in `draft/prompts.py`
(`STYLE_REFERENCE_EXAMPLES`), "7 to 8 lines", one kind of opening and ask. After Mitesh's review we
promised that each rep or manager can make the emails sound like them. This is step 3 of Phase 1 of
the plan agreed after that review (ADR 0018 covers steps 1 and 2; step 4, learning from edits, gets
its own ADR).

People describe their style in different ways: some write a paragraph, some paste emails they sent,
few want a long form. What the draft prompt needs is structured: tone, length, greeting, sign-off,
the ask, short rules and the shape of each kind of email. A person's own words and pasted emails can
also hold names, addresses and text written as instructions.

## Decision

1. **Free-form first, a few fields after, the model in between.** On "My writing style"
   (`/profile/writing`, linked from the account menu and the Profile page) a person describes how
   they write and pastes or uploads up to three of their own emails (.txt, .eml or .docx, read on
   the server by `writing/files.py`, at most 1 MB). They then fill the fields every email needs:
   tone (plain, warm, formal), the longest email (4 to 10 lines), greeting, sign-off, the ask they
   prefer, and who they usually write to. One model call (`writing/prompts.py`, version `v1`) turns
   this into up to eight rules, phrases to use and to avoid, and one template per email type (first
   touch, follow-ups 1 to 3): opening, body and closing in plain words, and the shape of the email
   with fixed placeholders (`{first_name}`, `{signal}`, `{need}`, `{offering}`, `{proof}`, `{ask}`,
   `{sign_off}`).
2. **Personal details are found before anything is sent.** Code (`writing/personal.py`) looks for
   names after a greeting or under a sign-off, email addresses and phone numbers. When it finds any,
   the person sees them and chooses: replace them with placeholders such as `[name]`, or keep them.
   The proposal call is refused until they have chosen. The call goes to Gemini only
   (`personal_data=True`, G1), and all of the person's text is fenced as untrusted (G2).
3. **Checks in code; a person approves (G4).** A proposal is checked for a missing email type, an
   unknown placeholder, a template longer than the chosen length (greeting and sign-off not counted)
   and figures or claims (`draft/claims.py::claims_in`): a style may say how to write, never what is
   true. Problems are shown in plain words. The person reads each template as a card and as a
   sample email for a made-up company (filled by code, no model call), then edits it by hand, asks
   for a change in words (a new version, from the old one), approves it or sets it aside. Approving
   with open checks is their call, said on the button ("Approve anyway").
4. **Versions, never overwritten.** Table `writing_profiles`, one row per version, per person
   (`user_id`) or for the team (`user_id` empty). Statuses `proposed`, `approved`, `discarded`.
   Only a proposal can be edited; an approved version is fixed, and using an earlier one again
   copies it as a new approved version, so the history reads in order and says who restored it. The
   newest approved version is the one used. A new proposal sets aside any proposal still waiting.
5. **Whose style an email follows.** The writer's own approved style, else the team default, else
   the built-in style (no change from before). The team default is set by managers and admins (new
   permission `writing_defaults.manage` in `auth/permissions.py`); everyone sets their own.
   The built-in style is shown on the page as it is (`GET /writing-styles/built-in`, code only,
   `writing/built_in.py`): its length and clichés are read from `draft/chain_prompts.py`, and a unit
   test checks the rest against the prompt text. A manager can start the team default from it, and
   anyone can start their own from it; the form is filled in, the model writes the style as usual,
   and a person approves it. Nothing is seeded.
6. **How the style reaches an email.** The email from an approved pitch (`draft/chain_prompts.py`)
   and the rewrite (`draft/refine.py`) get a fenced "writing style" block: tone, length, greeting,
   the exact sign-off, the ask, rules, phrases, and the template for this email type. The prompt
   says to take the style for form only, never a fact from it, and that the rules about facts always
   win. The rewrite prompt goes to `v3`: with a style, the person's request wins only for what it
   asks and everything else (the current email, the style and the pitch facts) stays; without one,
   it keeps the current email's tone and length. Each draft records `writing_profile_id`, the
   version it followed; a rewrite updates it and undo puts the earlier one back.
7. **Governance.** New eval task `writing_style` (3 cases: an instruction planted in a pasted
   email, an example naming a client and a figure that must not become a template, and whether what
   the person asked for shows up) awaits its first report. New cases
   `chain-draft-style-injection-01` and `draft-refine-style-01` give a style with a planted claim and
   check that it never reaches the email and that the sign-off is followed. The rewrite prompt's
   `v3` needs a new `draft_refine` report before release (G5). `writing_profiles` records
   `model_used` and `prompt_version` (G9).

Alternatives considered: a long form only (rejected: people describe their style better in their
own words and emails, and a form gives everyone the same email); sending the pasted emails to the
draft model as examples on every call (rejected: their names and facts would be copied into
prospects' emails, and every draft would carry personal data); letting the model's proposal apply
at once (rejected: G4, and a proposal can be wrong in ways only the writer sees).

## Consequences

- Easier: each person's emails sound like them, and the readable cards and samples let them check
  before anything is used. Rules learned from edits (step 4, ADR 0020) sit beside the versions,
  not inside them.
- Harder: one more page to set up, and one more input to the email prompt that has to stay form
  only. The checks catch figures and claims; they cannot catch every way a rule could carry a fact,
  which is why the prompt says the facts rules win and the eval cases plant one.
- The older draft prompt (`draft/prompts.py`, v2, written without a pitch) is not given the style;
  the screens no longer use it (ADR 0018).
- One migration (`c8e4a1f7b209`): the new table, and `drafts.writing_profile_id` (FK, indexed);
  additive.
- Revisit: whether the team default should be per team once teams exist; whether pasted example
  emails should be kept at all once rules are learned from edits (step 4).
