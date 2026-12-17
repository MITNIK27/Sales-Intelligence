# ADR 0018: The pitch chain: a reviewed reason before any email, and a true record of what was sent

**Status:** accepted
**Date:** 2026-12-11

## Context

Mitesh's sharpest objection to the product (December 2026) was to AI-written emails: they read as
generated and get ignored, and nothing shows the link between the prospect's real situation and
what we pitch. The link existed only inside the model's head.

What the code already had: every piece of that link has a verified source somewhere. The Company
Brief keeps findings with a quote, link and date (`OpportunityAssessment.findings`); offering fit
keeps a band and score decided in code with cited evidence (`OpportunityOfferingMatch`); case
studies and results sit in knowledge cards with their document and place (`KnowledgeCard`); and the
contact's part in the decision is known (`ContactOpportunityRelevance`). The draft prompt used
little of it, and the rule that marks a link "verified" or "inferred" lived only in the browser
(`buildGraph.ts`).

Two smaller problems sat underneath. A draft did not record who asked for it, the AI's original
text was overwritten by edits, and marking a draft sent from the Drafts page saved the stored text,
not what was on screen. Learning from edits (planned) needs the generated text and the sent text
both kept.

This is Phase 1 of the plan agreed after Mitesh's review (steps: 1 the draft record, 2 the pitch
chain, 3 each person's writing style, 4 learning from edits). This ADR covers steps 1 and 2; steps
3 and 4 get their own.

## Decision

1. **A draft keeps who asked for it, what the AI wrote and what was sent.** `drafts` gains
   `created_by_user_id`, `generated_subject` and `generated_body` (set once when the draft is
   written, never overwritten; a rewrite is the person's request and is kept in `revisions`), and
   `sent_subject`, `sent_body`, `sent_at`. Marking sent takes the text on screen, from every place a
   draft is sent (Drafts page, the company's People tab, Log outreach); an empty body is refused.
   Old rows keep empty values; nothing is guessed.
2. **A pitch chain comes before the email.** A new table `pitch_chains` (module `pitch/`) holds five
   links for one contact, offering and email type:
   - **Signal**: a fact about the company with its quote, link and date, chosen by code from the
     Brief's verified findings, then the company's news and hiring signals, then qualification points
     that passed with a quote (up to four, de-duplicated).
   - **Likely need**: one sentence per signal from one model call (`pitch/prompts.py`, version
     `v1`). It is **verified** when the offering fit cites the same piece of evidence (same content
     hash) and **inferred** otherwise. The rule from `buildGraph.ts` is now decided on the server.
   - **Our offering**: the offering, with its fit band, score and reasoning when it was judged.
   - **Proof**: case-study and result cards about that offering from our documents (`search_cards`
     gained a `kinds` filter), with the document, place and upload date.
   - **The ask**: one next step, written by code from the person's part in the decision, the kind of
     offering (a product can be shown, a service talked through) and which email this is.
   The other candidates are stored as alternatives, so a rep can swap the signal or the proof without
   another model call. The ask can be edited.
3. **Checks in code, and gaps said out loud.** No sourced signal, a signal without a quote, no need,
   a need that could not be written, an inactive offering, or no proof makes the chain `incomplete`,
   with each gap named in plain words. A person may still approve it by ticking "write it anyway";
   the email then carries "Approved with a gap: ..." among its flags.
4. **A person approves; only then is an email written (G4).** Statuses: `proposed`, `incomplete`,
   `approved`, `discarded`. The email is written from the approved chain only, with its own prompt
   (`draft/chain_prompts.py`, version `v1`): open on the signal, connect the need (an inferred need
   is suggested, never stated as fact), name the offering, cite the proof (none if there is none),
   end on the ask. The draft records `pitch_chain_id`, and a rewrite uses the chain as its grounding.
   A chain for another contact, email type or offering, or one not approved, is refused. The rep can
   also stop at the chain and copy it as talking points.
5. **The automatic run and company confirm build pitches, not emails.** Stage 4 of the one-prompt
   pipeline (ADR 0009), confirming a company, and bulk confirm build a `proposed` pitch for each
   primary contact. The worklist shows "Pitch ready to review". The offering is the run's
   best-scoring judged fit, or the first one chosen when fit has not been judged yet, on the
   company's Brief when it has one. A contact who already has a pitch waiting, or a draft that was not
   discarded, is skipped, so running again spends nothing.
6. **Governance.** The need prompt sees company facts and the offering, never the person's name, and
   uses the opportunity model order. The email prompt carries document passages and is built only by
   the Gemini draft generator (G1; a new check in `test_documents_reach_gemini_only.py`). Scraped
   and Brief text is fenced (G2). Both prompts have eval tasks (`pitch_need`, `draft_from_chain`) with
   injection and grounding cases, listed as awaiting their first report (G5). `pitch_chains` records
   `model_used` and `prompt_version` (G9).

Alternatives considered: asking the draft model to explain its reasoning after writing (rejected:
the explanation would be written to fit the email, not checked against sources); showing the Brief's
map beside the draft (rejected: the rep could not change it, and the email would not be held to it);
letting the model choose the proof (rejected: proof is a document card, so code can choose it and a
person can swap it).

## Consequences

- Easier: every email from the app can say why it was written and where each fact came from, and a
  rep can disagree with a link before any text exists. Learning from edits (step 4) has the
  generated and sent text to compare.
- Harder: one more step before an email. A company with no Brief, no signals and no documents gets
  an incomplete chain that says so, instead of a fluent email with nothing behind it; that is
  intended.
- The API still accepts a draft without a chain (the older v2 prompt), and the screens no longer ask
  for one. Removing that path is decided once the chain has been used on real accounts.
- Two migrations (`a7e3c9d51f28` the draft record, `b3d6f0a2c914` the pitch chains), both additive.
- Revisit: the offering choice in automatic runs when fit is judged before stage 4; a pitch for
  follow-ups that reuses the first chain; the first eval reports for both new tasks before the
  prompts change.
