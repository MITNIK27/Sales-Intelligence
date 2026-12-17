# ADR 0020: Learning from a person's edits, by their choice and with their approval

**Status:** accepted
**Date:** 2026-12-11

## Context

We told Mitesh that the edits people make to the AI's emails would teach the system. Step 1 of
Phase 1 (ADR 0018) already keeps, on every draft, the AI's original text and the exact text that
was sent. Step 3 (ADR 0019) gives each person an approved writing style. This is step 4: turning
their edits into rules they can see.

Two things shaped it. Edits belong to a person and say something about how they work, so reading
them should be their choice, not the company's. And a rule learned from emails about prospects
could carry a prospect's name or a claim into every later email, so a person must see each rule
before it is used, and code must check them first.

## Decision

1. **The record is kept for everyone; learning is opt-in.** When an email is marked sent, code
   (`writing/edits.py`, no model) stores who sent it (`drafts.sent_by_user_id`) and how much of the
   AI's text they changed: the share of words changed (0 to 1, spacing ignored) and the lines added
   and removed (`edit_share`, `lines_added`, `lines_removed`). Older drafts stay empty. Reading the
   edits to learn from them is off until the person turns it on, on their own style page.
2. **The person picks how often.** After every five emails they send (recommended), weekly,
   monthly, or only when they press "Learn now". Five sent emails queue a run when the fifth is
   marked sent; weekly and monthly runs are queued by the worker's existing timer, only when the
   period has passed since learning was turned on or last ran and something new was sent. A run
   counts as "ran" even when it fails, so a failure waits for the next turn instead of being
   retried every minute. One run per person waits at a time. Settings live in
   `writing_learning_settings`, one row per person, and only that person can change them.
   Managers and admins see who has it on and how often; they cannot turn it on for anyone.
3. **A run reads up to ten edited emails and proposes up to eight rules.** The job
   `learn_writing_style` takes the person's most recent sent emails that they changed (more than
   2% of words) or asked to have rewritten, with their rewrite requests. With none, no model is
   called. Otherwise one call (`writing/learn_prompts.py`, version `v1`) proposes short rules about
   form (openings, length, sign-off, words they cut) backed by more than one email or a request,
   and up to two sent emails that show their writing best. The emails are fenced (G2) and go to
   Gemini only, since they hold prospects' names (G1). Rules already in their style, or already
   proposed or accepted, are not proposed again.
4. **Code checks every rule before the person sees it.** A rule that names a person or company the
   emails were written to, or makes a figure or past-work claim (`draft/claims.py`), is left out,
   and the run says so in plain words (`style_learning_runs.checks`). The same filter is used by
   the eval, so both judge alike.
5. **The person decides each rule (G4).** Proposed rules appear as "Learned from your edits"; the
   person accepts, edits or removes each. Only accepted rules reach the email prompts, and at most
   eight at once. An edited rule is checked again; the model's own words stay in `original_text`.
   Accepted rules are added to the "writing style" block of the email and rewrite prompts, whether
   the person has an approved style, follows the team default, or uses the built-in style (then
   with the built-in length). The prompt templates do not change, so no prompt version moves.
6. **Good examples go back through the style page.** A sent email the model picked can be added to
   the person's style as an example; this starts a new style version through the normal flow, so
   names in it are found and shown first (ADR 0019).
7. **The trend.** The page shows, month by month, how many emails the person sent and how much of
   each they changed on average.
8. **Consent for later training, kept apart.** A separate tick, "my sent emails may be used later
   to improve a model for the whole team, with names removed", is stored
   (`share_for_training`) and used by nothing yet. Training a model is a later decision, made on
   data; the eval cases are never training data.
9. **Governance.** New eval task `learn_style` (3 cases: an instruction planted in a sent email,
   emails naming people, companies and a figure, and whether the person's real habits show up)
   awaits its first report (G5). `style_learning_runs` and `learned_style_rules` record
   `model_used` and `prompt_version` (G9).

Alternatives considered: learning for everyone by default (rejected: edits are the person's, and
the plan promised them the choice); applying learned rules at once and letting people remove them
later (rejected: G4, and one wrong rule changes every email); editing the approved style version
directly (rejected: approved versions never change, and people without a style of their own would
learn nothing); fine-tuning a model on the pairs now (rejected for now: too little data per person;
see the consent above).

## Consequences

- Easier: each person sees, in their own words, what their edits say about how they write, and
  how much they change the AI's emails over time. The record supports a later training decision.
- Harder: the learned rules and the approved style are two lists that both reach the prompt; the
  page shows both. A draft records the style version it followed, not the learned rules in use at
  that moment.
- The name check covers the people and companies in the emails read; it cannot know every name. A
  person still reads every rule before it is used.
- One migration (`d9a4e6b2c815`): four nullable `drafts` columns and three new tables; additive.
- Revisit: whether rules should expire or be re-checked after a few months; whether managers should
  see the edit trend for their team (not built; only the on/off list is shown).
