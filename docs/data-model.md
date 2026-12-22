# Data Model

_Last updated: 2026-11-24._

## Entities

### Organization (tenant)
The owning org. Only one exists today (internal use), but every other entity is scoped to an
`organization_id` from the start so multi-tenancy doesn't require a later migration.

- `id`, `name`, `created_at`

### User
A person who may sign in (Phase 9, [ADR 0017](decisions/0017-sign-in-and-access.md)). Sign-in is
Firebase Authentication with Google: Firebase proves who someone is, this table decides whether they
may use the app and with which role, linked by `firebase_uid`. No password is stored. Access is by
invitation: giving someone access creates the row with no `firebase_uid`, and their first sign-in
links it. People are deactivated (`status = disabled`), not deleted, so what they did keeps pointing
at them; only an invitation nobody used can be removed.

- `id`, `organization_id` (FK), `firebase_uid` (unique, nullable until the first sign-in), `email`
  (unique, lower-case), `display_name` (nullable, from Google), `role` (`admin` | `manager` | `rep`),
  `status` (`active` | `disabled`), `last_sign_in_at` (nullable, written at most every 15 minutes),
  `guide_seen_at` (nullable; when About SI was first shown to them, so it is shown once and never
  again, migration `e7b2c4d9a1f3`), `invited_by` (FK users, nullable; empty for the first admin), `created_at`, `updated_at`

### AccessRequest (table `access_requests`)
Someone signed in with an allowed Google account but no invitation, and pressed Request access.
Admins and managers see it on User Management and approve it (which gives access with a role) or
dismiss it. Kept after the decision as a record. One per person per 24 hours.

- `id`, `organization_id` (FK), `email`, `display_name`, `firebase_uid`, `message` (their note),
  `status` (`pending` | `approved` | `dismissed`), `requested_at`, `notified_at` and `notify_error`
  (for emailing admins, not switched on yet), `decided_by` (FK users), `decided_at`

### Who did what (Phase 9)
The signed-in person is recorded on: `documents.uploaded_by`, `document_audit.user_id`,
`review_decisions.user_id`, `ingestion_runs.created_by_user_id`, `jobs.created_by` (FK users, set
null if the user row goes) and `api_usage.user_id` (a plain id like the log's other ids). A job runs
as the person who queued it, so the model calls it makes are attributed to them too. Rows from
before Phase 9, scheduled work and scripts leave these empty.

### Product (shown in the app as "Our Offerings")
The org's own catalog of what it sells, so the recommendation and drafting layers have something
concrete to pitch. The table and API path keep the name `products`; only the wording in the app is
"offerings". An offering is either typed by hand (`source = manual`) or imported from the company
website and approved by a person (`source = website`). A website offering is never changed or
archived except by approving a proposal (see `OfferingProposal`). Removal means `status =
archived`, never a delete, because drafts and recommendations reference it. `kind` decides how a
draft pitches it: a product may offer a walkthrough, a service a short conversation.

- `id`, `organization_id` (FK), `name`, `description`, `kind` (`service` | `product`, default
  `product`), `source` (`manual` | `website`), `source_url` (nullable, unique per organization when
  set), `source_hash` (hash of the page text it was read from), `status` (`active` | `archived`),
  `last_seen_at`, `buyer_profile`, `profile_status`, `profile_hash`, `profile_source_hash`,
  `created_at`, `updated_at`

`buyer_profile` (JSON, nullable) says who buys and influences the offering: `buyer_functions`,
`influencer_functions`, `problems`, `keywords` and `area_tags`. It describes business functions, not
job titles, is generated once from the offering's description and is editable on the Our Offerings
page. `profile_status` is `generated` or `edited` (a person's edit is never called stale);
`profile_hash` fingerprints the profile and is part of the cache key for anything judged with it;
`profile_source_hash` fingerprints the name, description and type it was generated from, so a
changed description marks a generated profile as possibly out of date.

### OfferingProposal
What the website importer found and a person has not yet decided on. The importer only ever writes
these rows; approving one is the only path that creates, changes or archives a `Product`. Pending
removal proposals are the importer's own staging rows and are withdrawn automatically when the page
turns out to be alive.

- `id`, `organization_id` (FK), `product_id` (FK, null for a new offering), `change` (`new` |
  `changed` | `removed`), `status` (`pending` | `approved` | `rejected`), `kind`, `name`,
  `description`, `source_url`, `content_hash`, `origin` (`site` | `extra` | `post` | `menu`),
  `source_excerpt` (the page text it came from, for comparison), `grounding_flags` (wording the
  grounding check could not find on the page), `detected_at`, `decided_at`

### OfferingPage (the page ledger)
One row per website page ever considered, so an unchanged page costs no scrape and no model call
on the next check. Addresses are stored in one canonical form (lowercase host, no `www`, no
fragment or query, no trailing slash except the root).

- `id`, `organization_id` (FK), `url` (unique per organization), `lane` (`site` | `extra` | `post` |
  `menu`), `title`, `lastmod` (from the sitemap), `content_hash`, `verdict` (`offering` |
  `not_offering` | `failed`), `reason`, `last_fetched_at`, `last_checked_at`, `force_extract`
  (set when a person asks for a page to be read as an offering), `extra` (JSONB)

### IngestionRun (job)
One CSV upload or one Market Discovery request. Tracks the batch through the pipeline.

- `id`, `organization_id` (FK), `source_type` (`csv` | `market_discovery`), `status`,
  `created_by_user_id`, `context` (JSON, nullable: what the rep chose when confirming a Market
  Discovery run, namely `product_ids`, `role_category_ids` and `market_fit_criteria`; it used to
  live only in the job payload), `created_at`

### IngestionRunCompany
Which companies a run is about. One company can belong to many runs, so membership is its own
table; `Company.source_ingestion_run_id` only names the first run that created it. `relation` is
`created` (this run found and created the company), `reused` (taken from the existing index) or
`matched` (found live but already existed). Unique on (`run_id`, `company_id`). Runs older than the
table were backfilled insert-only from the old sources (the company's source run and the run
summary's `company_ids`), and readers still honour those sources.

- `id`, `organization_id` (FK), `run_id` (FK), `company_id` (FK), `relation`, `created_at`

### Company
Deduplicated by domain (primary) within an organization.

- `id`, `organization_id` (FK), `name`, `domain`, `industry`, `employee_count_range`,
  `description`, `source_ingestion_run_id` (FK), `created_at`, `updated_at`
- `dismissed_at`, `dismissed_reason`, `dismissed_note` (all nullable): the "Not a fit" mark.
  `dismissed_reason` is one of a fixed list (`wrong_industry`, `wrong_size`, `wrong_location`,
  `not_a_real_company`, `already_a_customer`, `other`), shared with the frontend and checked by
  `governance_checks/test_not_a_fit_reasons_match.py`. `dismissed_at` set means dismissed.
- `discovery_evidence` (JSON, nullable): what Market Discovery saw when it proposed the company (the
  source snippet, the extraction model's own reasoning and the market that was asked for), kept so
  a later review can tell why the search got it wrong.

A dismissed company is hidden from lists by default (`GET /companies?dismissed=hide|include|only`),
left out of the discovery reuse index and out of every automatic job (auto pipeline, bulk
qualification, bulk scrape, contact verification, the Needs Review queue, follow-up reminders,
dashboard figures, run results). Finding it again in a later Market Discovery run does not revive
it (the run counts it as `skipped_dismissed`). Drafting and role classification for it are refused
until it is restored. Existing outreach is never touched. If a company has logged outreach or sent
drafts the server refuses to dismiss it (409) until the person confirms.

### Contact
A person at a Company. Deduplicated by (company_id, email) once an email is known.

- `id`, `organization_id` (FK), `company_id` (FK), `full_name`, `role_title`, `seniority`,
  `created_at`, `updated_at`

### ContactChannel
An email or phone number for a Contact, with provenance and (later) verification status.

- `id`, `contact_id` (FK), `channel_type` (`email` | `phone`), `value`,
  `verification_status` (`unverified` | `valid` | `invalid` | `unknown`, default `unverified`),
  `source` (which provider/scrape produced it), `created_at`

### EnrichmentRecord
Raw payload from a given source for a Company or Contact — kept for provenance/auditability and
to allow re-processing when a source/provider changes.

- `id`, `organization_id` (FK), `entity_type` (`company` | `contact`), `entity_id`,
  `source`, `raw_payload` (JSONB), `fetched_at`, `company_opportunity_id` (FK, nullable)

`company_opportunity_id` is set when a record was gathered for one business area of a company (for
example a search focused on that area); null means company-level evidence shared by every area.
Area evidence has its own `source` prefix (`opportunity:`), so the company-level signal lists never
include it.

### Recommendation
Internal sales-prep intelligence for a (Company, Contact) pair — what to pitch, why, how
(talking points). Read by the salesperson before they reach out; **not** customer-facing message
copy (that's a separate Reach Out concern).

- `id`, `organization_id` (FK), `company_id` (FK), `contact_id` (FK, nullable),
  `product_id` (FK), `pitch_summary`, `why_this_company`, `talking_points` (JSONB/text),
  `model_used`, `prompt_version` (nullable), `company_opportunity_id` (FK, nullable), `opportunity_assessment_id` (FK,
  nullable), `created_at`

A recommendation written for an opportunity records it and the assessment version it was grounded
in, and is unique per (opportunity, offering, assessment version), so reopening a page or a double
click cannot create a duplicate. Earlier recommendations have no opportunity and read as general.

### QualificationCriterion
An org-defined rule a company will be judged against (e.g. "minimum IT spend", "digital
transformation maturity") — user/org-configurable, not hardcoded (Phase A2.1). `is_disqualifying`
is explicit on the criterion itself rather than inferred from wording by a future judgment step:
if a company clearly fails an `is_disqualifying` criterion, that's an automatic not-qualified
verdict. `is_active` retires a criterion without deleting it or breaking judgment history that
references it. No judgment logic exists yet as of this phase — see Phase A2.2 in
[`docs/roadmap.md`](roadmap.md).

- `id`, `organization_id` (FK), `name`, `description`, `is_disqualifying`, `is_active`,
  `created_at`, `updated_at`

### QualificationResult
A point-in-time qualification judgment for a Company against the org's active criteria at that
moment (Phase A2.2). Append-only, same spirit as `Recommendation`: re-checking creates a new row
rather than overwriting, so history (including "was this qualified before, and is it still now")
is preserved. `overall_verdict` is computed deterministically in code from `criteria_results` —
never decided by the LLM. Only `is_disqualifying` criteria gate the overall verdict; the LLM's
only job is judging each individual criterion against the evidence. `criteria_results` is a
snapshot of each criterion **as it was when judged** (name, `is_disqualifying`), not a live
reference, so a later edit to a `QualificationCriterion` never rewrites past judgment history.

Each criterion verdict must now be evidence-backed (`qualification/evidence.py`): the model cites
an `evidence_ref` (a company field, or a numbered signal like `S2`) and an `evidence_quote` that
must appear verbatim in that cited source — a verdict whose quote doesn't actually check out is
downgraded to `could_not_determine` in code before it's persisted, never trusted as a bare
assertion. `priority_score`/`score_breakdown` (nullable — only qualified/undetermined companies
that reach the ranking step get one) hold the deterministic, auditable Priority Score
(`qualification/ranking.py`) used to pick the best-scoring companies for role-classification/
drafting, not just the first ones discovered.

`focus` (nullable) records the area a Quick Check was asked to judge fit around (for example a
technology or service line). It is empty for every other result, so a focused result is never
mistaken for a general one.

- `id`, `organization_id` (FK), `company_id` (FK), `overall_verdict`
  (`qualified` | `not_qualified` | `could_not_determine`), `criteria_results` (JSONB — per-entry
  `{criterion_id, criterion_name, is_disqualifying, verdict, reasoning, evidence_ref,
  evidence_quote}`), `priority_score` (float, nullable), `score_breakdown` (JSONB, nullable),
  `focus` (nullable), `model_used`, `prompt_version` (nullable), `created_at`

### QualificationCriterionResult (Phase 8a)
The same per-criterion judgments as `criteria_results`, one row each, so they can be counted and
filtered in SQL (the dashboard reads these). Written together with the JSON; the JSON column stays
for one release and is then dropped. `criterion_id` is a copied value, not a foreign key, because
criteria defined for a single search are never saved as rows.

- `id`, `organization_id` (FK), `qualification_result_id` (FK, cascade delete), `position` (order
  judged; unique per result), `criterion_id`, `criterion_name`, `is_disqualifying`, `scope`
  (`org` | `run`), `verdict` (`met` | `not_met` | `could_not_determine`), `status`
  (`PASS` | `FAIL` | `UNKNOWN`), `reasoning`, `evidence_ref`, `evidence_quote`, `confidence` (0-1,
  nullable), `source`, `url`, `created_at`

### RoleCategory
An org-defined function a `Contact` can be classified against (e.g. "Vendor / IT Procurement") —
user/org-configurable, not hardcoded, same reasoning as `QualificationCriterion` (Phase A3).
`is_primary_target` is no longer set or shown: which roles are targets is now chosen per
Market Discovery run (see `RoleRelevanceResult`), and the column is kept only so existing rows and
history stay valid. `framing_style` (`business` | `technical`,
Phase B) is likewise explicit — which register Phase B's draft generator writes in for a contact
matched to this category, never inferred by the LLM. `is_active` retires a category without
breaking classification history that references it.

- `id`, `organization_id` (FK), `name`, `description`, `is_primary_target`, `is_active`,
  `framing_style`, `created_at`, `updated_at`

### RoleRelevanceResult
A point-in-time role-relevance classification for a Contact against the org's active role
categories at that moment (Phase A3). Append-only, same spirit as `QualificationResult`:
re-classifying creates a new row rather than overwriting. `priority`
(`primary` | `secondary` | `not_relevant`) is computed deterministically in code, never decided by
the LLM, whose only job is matching a contact to the best-fitting category (or none). A run may
name target role categories: matches in those are `primary`, other matches `secondary`. When no
targets are named, every matched contact is `primary`, so no role is filtered out before a person
has looked at the contacts. Rows written before this change keep the priority they were given. `matched_category_name`/`is_primary_target`/
`matched_category_framing_style` are a snapshot **as judged**, not a live reference, so a later
edit to a `RoleCategory` never rewrites past classification history. See
[ADR 0006](decisions/0006-role-relevance-classification.md).

- `id`, `organization_id` (FK), `company_id` (FK, denormalized from `contact_id` for cheap
  per-company queries), `contact_id` (FK), `matched_category_id` (FK, nullable),
  `matched_category_name` (nullable), `is_primary_target`, `matched_category_framing_style`
  (nullable), `priority`, `reasoning`, `model_used`, `prompt_version` (nullable), `created_at`

### OutreachActivity
A logged outreach attempt or response (Phase C). Append-only, same spirit as
`QualificationResult`/`RoleRelevanceResult` — logging a new touch never overwrites a prior one.
Logging a `sent` activity auto-derives `Contact.status`/`next_follow_up_at`/`next_follow_up_channel`
via the send-window cadence rule (`outreach/cadence.py`); logging a `response_received` clears the
follow-up and marks the contact `responded`, leaving the next step to a human. `draft_id` (Phase B,
nullable) links back to the `Draft` that was approved and sent, when this activity was logged from
one rather than typed manually. See [ADR 0007](decisions/0007-tracker-cadence.md).

- `id`, `organization_id` (FK), `contact_id` (FK), `draft_id` (FK, nullable), `channel`
  (`email` | `linkedin`), `activity_type` (`sent` | `response_received`), `template_variant`
  (nullable, free-text — defaults from `Draft.draft_type` when logged from one), `notes`
  (nullable), `occurred_at`, `created_at`

### Draft
A generated first-touch/follow-up outreach message for one contact (Phase B) — customer-facing
message copy, unlike `Recommendation`'s internal sales-prep notes. Unlike every append-only
judgment log above, a `Draft` is a work-in-progress document a rep edits before sending: mutable
(`updated_at`), closer in spirit to `RoleCategory`/`Product` than to `QualificationResult`.
Regenerating does not create a new row automatically; editing mutates the same row in place.
`recommendation_id` (nullable) grounds the draft's proof-point content in an existing
`Recommendation` for the same (company, product) when one exists, rather than re-deriving
credibility content from scratch. `status` moves `draft` → `sent` (when logged via an
`OutreachActivity`) or `draft` → `discarded`. See
[ADR 0008](decisions/0008-outreach-draft-generation.md).

A rep may now give the auto-pipeline *more than one candidate* product at confirm time, but this
row's own `product_id` stays a single required FK regardless — it always records the one product
the draft generator actually chose to pitch for this specific company/contact, never a list.

- `id`, `organization_id` (FK), `company_id` (FK), `contact_id` (FK), `product_id` (FK),
  `recommendation_id` (FK, nullable), `company_opportunity_id` (FK, nullable), `draft_type` (`first_touch` | `follow_up` (the first
  follow-up) | `follow_up_2` | `follow_up_3`), `channel`
  (`email` — LinkedIn deferred), `subject` (nullable, email only), `body`, `status`
  (`draft` | `sent` | `discarded`), `model_used`, `prompt_version` (nullable),
  `grounding_flags` (JSON list, nullable), `created_at`, `updated_at`
- Added 2026-12 ([ADR 0018](decisions/0018-pitch-chain.md)): `created_by_user_id` (FK users,
  nullable: who asked for it), `generated_subject` and `generated_body` (the AI's text, set once and
  never overwritten), `sent_subject`, `sent_body` and `sent_at` (the text on screen when it was
  marked sent), `pitch_chain_id` (FK `pitch_chains`, nullable: the approved pitch it was written
  from). All empty on older rows.
- Added 2026-12 ([ADR 0019](decisions/0019-writing-style.md)): `writing_profile_id` (FK
  `writing_profiles`, nullable, indexed: the approved style version the email or its last rewrite
  followed; empty when the built-in style was used). Undo puts the earlier value back.
- Added 2026-12 ([ADR 0020](decisions/0020-learning-from-edits.md)): `sent_by_user_id` (FK users,
  nullable, indexed: who logged it as sent), `edit_share` (share of words changed from the AI's text,
  0 to 1), `lines_added`, `lines_removed`. Worked out by code when it is marked sent; empty when the
  AI's text is not known.

`grounding_flags` holds what `draft/claims.py` found in the finished email: figures (percentages,
money, multipliers, counts of years or clients) and past-work wording ("case study", "our clients",
"we helped", "trusted by") that were not in what the draft was given (company description,
offering, recommendation, research signals, earlier emails), at most five. The app shows them as
"Check before sending". They warn and never block, are worked out when the draft is generated (not
after a person edits it), and are empty on drafts written before the check existed.

### PitchChain (table `pitch_chains`)
The reviewed reason for one email ([ADR 0018](decisions/0018-pitch-chain.md)): for one company,
contact, offering and email type, five links in `links` (JSONB): `signal` and `proof` as
`{chosen, alternatives}`, `need` (`{text, verified}`), `offering` (name, kind, fit band, score,
reasoning) and `ask` (`{text, role, edited}`). `checks` lists each gap in plain words. A person
approves it before an email is written; swapping a link or editing the ask changes the same row
until then, and an approved or discarded chain no longer changes.

- `id`, `organization_id` (FK), `company_id` (FK), `contact_id` (FK), `product_id` (FK),
  `company_opportunity_id` (FK, nullable), `draft_type`, `status` (`proposed` | `incomplete` |
  `approved` | `discarded`, CHECK), `links` (JSONB), `checks` (JSONB list), `created_by_user_id`,
  `approved_by_user_id` (FK users, nullable), `approved_at`, `model_used`, `prompt_version`
  (nullable when no model was called), `created_at`, `updated_at`

### WritingProfile (table `writing_profiles`)
One version of a person's writing style, or of the team's default when `user_id` is empty
([ADR 0019](decisions/0019-writing-style.md)). The model proposes it from what the person wrote; it
is used only once approved, and the newest approved version is the one used. Only a proposal can be
edited; restoring an earlier version copies it as a new approved version. Versions are numbered per
person (and for the team), unique through two partial indexes.

- `id`, `organization_id` (FK), `user_id` (FK users, nullable = team default), `version`, `status`
  (`proposed` | `approved` | `discarded`, CHECK), `description`, `example_emails` (JSONB, up to 3),
  `tone` (`plain` | `warm` | `formal`, CHECK), `max_lines` (4 to 10, CHECK), `greeting`, `sign_off`,
  `preferred_ask`, `audience_roles` (JSONB), `rules`, `phrases_use`, `phrases_avoid` (JSONB lists),
  `templates` (JSONB: per email type, `opening`, `body`, `closing`, `skeleton`), `checks` (JSONB:
  problems found by code), `edited`, `based_on_version`, `change_request`, `created_by_user_id`,
  `approved_by_user_id` (FK users), `approved_at`, `model_used`, `prompt_version`, `created_at`,
  `updated_at`

### WritingLearningSettings (table `writing_learning_settings`)
One person's choice about learning from their edits ([ADR 0020](decisions/0020-learning-from-edits.md)).
Off until they turn it on; only they can change it.

- `id`, `organization_id` (FK), `user_id` (FK users, unique), `learn_from_edits`, `cadence`
  (`every_5` | `weekly` | `monthly` | `manual`, CHECK), `share_for_training` (a separate consent,
  used by nothing yet), `enabled_at`, `last_run_at`, `created_at`, `updated_at`

### StyleLearningRun (table `style_learning_runs`)
One reading of a person's recent edits: which sent drafts it read, which it suggested as examples,
and what code left out, in plain words.

- `id`, `organization_id` (FK), `user_id` (FK users), `status` (`done` | `no_edits` | `failed`,
  CHECK), `trigger` (the cadence, or `manual`, CHECK), `draft_ids`, `example_draft_ids`, `checks`
  (JSONB lists), `error`, `model_used`, `prompt_version` (empty when no model was called),
  `created_at`, `updated_at`

### LearnedStyleRule (table `learned_style_rules`)
A rule proposed from a person's edits. It reaches the email prompts only once they accept it, at
most eight at once.

- `id`, `organization_id` (FK), `user_id` (FK users), `run_id` (FK `style_learning_runs`), `text`
  (as the person kept it), `original_text` (the model's words), `status` (`proposed` | `accepted` |
  `removed`, CHECK), `decided_at`, `model_used`, `prompt_version`, `created_at`, `updated_at`

### CompanyOpportunity
A company seen through one business area, for example "cloud migration"; `area_key` `general` is the
company as a whole. It is the stable context that everything specific to an area hangs on, so two
areas for one company can never collide. Unique on (`organization_id`, `company_id`, `area_key`),
where the key is a normalised slug of the label, so the same area typed two ways is one row.
`origin` is `quick_check`, `market_discovery`, `suggested` or `manual`; `status` is `suggested`
(proposed from evidence, nothing deep researched yet), `active` or `archived`. `industry_context`
snapshots the company's industry when the opportunity was created. A company in several Market
Discovery runs still has one opportunity per area; run membership lives in `ingestion_run_companies`.

- `id`, `organization_id` (FK), `company_id` (FK), `area_key`, `area_label`, `origin`, `status`,
  `industry_context`, `created_by_run_id` (FK, nullable), `suggestion_reason`, `research_log`
  (JSON, nullable), `created_at`, `updated_at`

`research_log` records what each research collector (`news`, `hiring`, `web`) did last time: when,
what it searched, how much it found, any error and, for hiring, the number of open roles and the
count of matching postings over time (a trend needs two counts). It decides what is still fresh and
is the source of the plain "searched, found nothing" statements on an assessment.

### OpportunityAssessment
What the evidence says about a company in one area at one point in time. Append-only and versioned
per opportunity (unique on `company_opportunity_id`, `version`). Each finding (kind: initiative,
hiring, news, partnership or technology) cites its evidence by stable identity: the record id (or
company field), source address, fetch time, a hash of the text it was found in and the exact quote,
which must appear verbatim in that text or the finding is dropped (`dropped_count`). The verdict
(`supported`, `emerging`, `weak` or `insufficient_evidence`) is computed in code from the verified
findings (`opportunity/sufficiency.py`), never by the model: a company's own description can never
lift it above `weak`, and a `hiring` finding needs an actual job posting. `not_found` lists what was
looked for and not found. `evidence_set_hash` fingerprints everything the model was shown and, with
`prompt_version`, is the cache key: unchanged evidence is not judged again.

- `id`, `organization_id` (FK), `company_opportunity_id` (FK), `version`, `verdict`, `summary`,
  `findings` (JSON), `not_found` (JSON), `dropped_count`, `evidence_count`, `evidence_set_hash`,
  `prompt_version`, `model_used`, `created_at`

### OpportunityOfferingMatch
How well one offering fits a company in one area, at one point in time. Append-only. The model
explains the fit and cites evidence (each citation is verified); the **band** (`strong`,
`potential`, `weak`, `insufficient_evidence`) and the 0 to 100 `score` are computed in code from
`factors`: the number of distinct pieces of verified evidence, whether the offering belongs to the
area (its area tags share a word with it), how many of its profile keywords the evidence uses, and
the opportunity's verdict. `strong` needs at least two pieces of verified evidence, the offering
belonging to the area and an opportunity that is supported or emerging. A match is reused while the
latest assessment, the offering's `profile_hash`, the evidence fingerprint and the prompt version
are unchanged. `needs_review` is set when a citation failed verification or a "possible" fit rests
on alignment alone.

- `id`, `organization_id` (FK), `company_opportunity_id` (FK), `product_id` (FK), `assessment_id`
  (FK, nullable), `band`, `score`, `factors` (JSON), `reasoning`, `evidence` (JSON, verified
  citations), `needs_review`, `profile_hash`, `evidence_set_hash`, `prompt_version`, `model_used`,
  `created_at`

### ContactOpportunityRelevance
What part a contact plays for an opportunity, optionally for one offering. Append-only. A model's
judgment and a person's override are different rows told apart by `source`: on read, the latest
human row wins and the model's row stays visible beneath it, and a human row with role `revert`
withdraws an earlier override. The model sees only the title, seniority, company context, area and
the offering's buyer profile, labelled `C1`, `C2`..., never a name or id. Roles are `decision_maker`,
`influencer`, `user` and `not_relevant`; low-confidence results are flagged `needs_review`. A contact
is judged again only when the title or seniority (`contact_hash`), the assessment, the offering
profile or the prompt version changed.

- `id`, `organization_id` (FK), `company_opportunity_id` (FK), `contact_id` (FK), `product_id` (FK,
  nullable), `source` (`model` | `human`), `role`, `function`, `reasoning`, `confidence`,
  `needs_review`, `note`, `assessment_id` (FK, nullable), `profile_hash`, `contact_hash`,
  `prompt_version`, `model_used`, `created_at`

### ApiUsage
One row per call, or retry attempt, to a paid or rate-limited service: a language model (Gemini,
Groq), a web search query (Serper) or a context.dev request. Append-only operational log written
in its own short session, so a rolled-back job keeps its cost record. The company, run, job and
opportunity ids are plain columns with no foreign keys on purpose, so the log survives a test-data
wipe. `est_cost_usd` is an estimate from published prices (`usage/pricing.py`), not a bill; Groq
calls record tokens but no cost because no price was found. Read it with
`backend/scripts/usage_report.py`.

- `id`, `created_at`, `organization_id`, `job_id`, `run_id`, `company_id`, `opportunity_id`,
  `user_id` (all nullable; `user_id` since Phase 9), `provider` (`gemini` | `groq` | `serper` | `contextdev`), `kind` (`llm` |
  `search` | `credits`), `model`, `task` (the job type, `api:<route>` for a call made inside a web
  request, or `unspecified`), `status` (`ok` | `error`), `tokens_in`, `tokens_out`, `units`
  (queries or credits), `latency_ms`, `est_cost_usd`
- `cached_tokens`, `thinking_tokens` (nullable): read from the Gemini reply. Cached tokens stay
  inside `tokens_in` and thinking tokens stay inside `tokens_out`, so cost estimates do not move.
  They show whether Gemini's automatic caching is working. Rows from before are empty.
- `error` (nullable): why a failed call failed, the provider's own message, shortened, with
  key-like text removed. `scripts/usage_report.py` lists failed calls by reason.

### CompanySnapshot (table `company_snapshots`)
The cached answer of a Quick Look (the app's "Quick Check"): what a company does, which of our
offerings it might fit, the sources, and a yes / maybe / no call. One row per organization and
domain (unique `uq_snapshots_org_domain`). It is **not** a company: nothing reaches the Companies
list until a person saves it (`POST /quick-look/save`). The model proposes offerings, code verifies
that each quoted source text exists and computes the call. `offerings_hash` fingerprints the
offerings it was judged against, so changing Our Offerings makes the snapshot stale.

- `id`, `organization_id` (FK), `domain`, `name`, `summary` (JSON), `sources` (JSON list),
  `offerings_hash`, `model_used`, `prompt_version`, `created_at`

### QuickCheckEntry (table `quick_check_history`)
One Quick Check a person ran, with a copy of the answer they got. The snapshot keeps only the
latest answer per website (a refresh or a new focus replaces it), so this is what lets a person see
what they checked before and what it said then. Each person sees only their own checks; rows with
no `user_id` were made before history was kept (the migration copies every existing snapshot in as
one) and are shown to everyone. Shown on the Quick Check page under "Your earlier checks"
(`GET /quick-look/history`, `/history/checks?domain=`, `/history/entries/{id}`). Wiped with the
snapshots by `scripts/reset_test_data.py`; removed with its snapshot (cascade).

- `id`, `organization_id` (FK), `user_id` (FK users, set null), `snapshot_id` (FK
  company_snapshots, cascade), `domain`, `name`, `asked` (what was typed), `focus`, `criteria`
  (JSON list of the questions asked), `call`, `summary` and `sources` (JSON, the answer as given),
  `cached` (a saved answer was shown), `refreshed`, `model_used`, `prompt_version`, `created_at`

### KnowledgeThread (table `knowledge_threads`)
One conversation on the search at the top of Our Offerings (Phase 12, ADR 0023): a first question and
its follow-ups. Each person sees only their own (`GET /knowledge-search/history`). Wiped by
`scripts/reset_test_data.py`.

- `id`, `organization_id` (FK), `user_id` (FK users, set null), `title` (the first question, cut
  short), `business_units` (JSON list; empty means all), `created_at`, `updated_at`

### KnowledgeTurn (table `knowledge_turns`)
One question in a conversation and the answer it got, as it was given. `answer` is the checked
answer: the written answer with K/O labels, offerings that fit, proof, gaps, steps to get ready, the
suggested Market Discovery request and Quick Check focus, and follow-up questions. `sources` holds a
copy of every source it cited: document name, place, quoted text, ids. When no answer could be
written, it holds the passages that matched. `status` is ok or failed (CHECK), with `error` saying why.
Removed with its conversation (cascade).

- `id`, `thread_id` (FK knowledge_threads, cascade), `position` (unique per thread), `question`,
  `status`, `answer` (JSON), `sources` (JSON list), `error`, `model_used`, `prompt_version`,
  `created_at`

### ActivityLog (table `activity_log`)
One short row per change to something people maintain by hand (role categories first): who, what
(`action`: created, updated, deleted, restored), a one-line plain `summary`, and `before` and `after`
copies, so a deletion can be undone from the history shown under the role categories. Append-only;
`entity_id` has no foreign key so the history outlives the thing; `user_id` is a real key (empty for a
change the system made itself, such as a starter default).

### SeedPack (table `seed_packs`)
Which starter data has been applied to this database (`name`, `version`), so it is applied once and a
deletion made later stays. The packs are files in `app/modules/seed/data/` and ship with the app; today
that is the role categories. Offerings are never seeded.

### ServiceHeartbeat (table `service_heartbeats`)
One row per background service (the worker), replaced every few seconds: when it was last seen, when
this process started, its process id, and what it is doing. The app and the Monitor tab read it to tell
a running worker from a stopped one; a missing row or table means "unknown", never "down".

### ReviewDecision (table `review_decisions`)
Append-only record of what a person decided about something the system flagged (control G4 in
[`ai-governance.md`](ai-governance.md)). Written by `modules/review/` when a flagged company or
contact is confirmed, a contact is deleted, or a company is marked "not a fit" or restored.
`snapshot` is what the person saw at the time (never names or emails); `flag_reason` is the
system's own reason for flagging. This is the data a future Market Discovery judge and the
accuracy evals will learn from.

- `id`, `organization_id`, `subject_type` (`company` | `contact`), `subject_id`, `company_id`
  (nullable), `decision` (`confirmed` | `deleted` | `not_a_fit` | `restored`), `was_flagged`,
  `flag_reason` (nullable), `reason_code` (nullable, the "not a fit" reasons above), `note`
  (nullable, typed by a person, up to 500 characters), `snapshot` (JSON, nullable), `created_at`

Ids here are plain columns with no foreign keys, like `ApiUsage`, so the log outlives a test-data
wipe.

### AI-written rows: model and prompt version
Every table a model writes to records `model_used` and `prompt_version` (control G9, enforced by
`governance_checks/test_ai_rows_record_model_and_prompt.py`): drafts, qualification results, role
relevance results, recommendations, opportunity assessments, offering matches, contact relevance,
pitch chains, writing styles, learning runs, learned style rules, company snapshots, offering proposals, document picture descriptions, document summaries and
knowledge cards. Rows written before 2026-11-04 have them empty on
purpose, and offering proposals made from a 404 check (removals) stay empty because no model wrote
them.

### CreditTransaction
Ledger entry for a credit-consuming action. Balance is always derived from summing the ledger —
never a mutable counter — so usage is auditable.

- `id`, `organization_id` (FK), `action_type` (`enrichment` | `verification` | `ai_call`),
  `amount`, `related_entity_type`, `related_entity_id`, `created_at`

### Job
Background work unit backing the simplified job queue (see `docs/architecture.md`).

- `id`, `organization_id` (FK), `job_type`, `status` (`pending` | `running` | `done` | `failed`),
  `payload` (JSONB), `result` (JSONB, nullable), `error` (text, nullable), `created_at`,
  `started_at`, `finished_at`

## Relationships

```
Organization 1──* User
Organization 1──* Product
Organization 1──* OfferingProposal
Organization 1──* OfferingPage
Product 1──* OfferingProposal        (nullable — a new offering has no product yet)
Organization 1──* IngestionRun
Company 1──* CompanyOpportunity
CompanyOpportunity 1──* OpportunityAssessment
CompanyOpportunity 1──* EnrichmentRecord   (nullable: area evidence; null = company-level)
IngestionRun 1──* IngestionRunCompany
Company 1──* IngestionRunCompany     (a company can belong to many runs)
Organization 1──* Company
IngestionRun 1──* Company            (companies sourced by a given ingestion run)
Company 1──* Contact
Contact 1──* ContactChannel
Company/Contact 1──* EnrichmentRecord (polymorphic via entity_type/entity_id)
Company 1──* Recommendation
Product 1──* Recommendation
Organization 1──* QualificationCriterion
Company 1──* QualificationResult
Organization 1──* RoleCategory
Contact 1──* RoleRelevanceResult
Company 1──* RoleRelevanceResult
Contact 1──* OutreachActivity
Draft 1──* OutreachActivity          (nullable — only when logged from an approved draft)
Company 1──* Draft
Contact 1──* Draft
Product 1──* Draft
Recommendation 1──* Draft            (nullable — grounding, not required)
Contact 1──* PitchChain
PitchChain 1──* Draft                (nullable — the approved pitch an email was written from)
User 1──* WritingProfile             (nullable user — empty for the team default)
WritingProfile 1──* Draft            (nullable — the style version an email followed)
User 1──1 WritingLearningSettings
User 1──* StyleLearningRun 1──* LearnedStyleRule
Organization 1──* CreditTransaction
Organization 1──* Job
Organization 1──* CompanySnapshot    (one per domain; not a Company until saved)
CompanySnapshot 1──* QuickCheckEntry (each check, with the answer then; per person)
User 1──* KnowledgeThread 1──* KnowledgeTurn (searches on Our Offerings; per person)
ReviewDecision *──1 Company/Contact  (by id only, no foreign key; append-only log)
ApiUsage       *──1 Job/Run/Company  (by id only, no foreign key; append-only log)
```

This is deliberately not yet a full ER diagram with cardinalities/constraints — that will firm
up as Phase 1 migrations are written. This document should be kept current as the schema
evolves.

## Documents (Phase 8b)
The knowledge base: decks, PDFs, Word, Markdown and text files about what we sell. **No original file
is kept.** An upload sits in `document_uploads` only until the background job has read it (a failed
read is held for 24 hours so it can be run again); what remains is the text the file said.

- `documents`: the library entry (`name`, optional `uploaded_by`, `organization_id`). The offerings it
  is about are in `document_offerings` (none = general, like a company deck).
- `document_versions`: one per upload. A changed deck becomes a new version; the old one keeps being
  used until the new one is read, then it is archived (`is_current` false) but kept. At most one
  current version per document (partial unique index). `status` is `queued` | `processing` | `ready`
  | `failed`. `content_hash` (SHA-256) stops the same bytes being stored twice.
- `document_pages`: everything a file said on one page, slide or section, in reading order.
- `document_chunks`: the passages search finds (about 1000 characters, slide- and page-aware, split
  at sentences, tables split by rows with the header repeated), each with its locator ("Slide 7") and
  heading path for citation. `tsv` is a full-text column the database keeps itself; `embedding`
  (`vector(768)`, Gemini `gemini-embedding-001`, unit length) and `embedding_model` are filled by a
  separate background job (`embed_document`) after the file is read, so a spent quota never fails a
  read. An HNSW cosine index serves nearest-neighbour search. Search merges meaning and words by
  reciprocal rank fusion over the current version of each document.
- `document_assets`: pictures, charts, unreadable tables and scanned pages that a model described
  (Gemini vision, optional), or that were skipped or failed. These words are written by a model, so
  each row records `provider`, `model_used`, `prompt_version`, tokens and estimated cost (G9).
- `document_ingestion_events`: what happened while a version was read, with timings and errors.
- `document_audit`: one line per upload, new version, re-read, rename and delete, with the document's name at the time. Not tied to the document by a foreign key, so it survives a delete (the ingestion events above do not). `user_id` is filled once login exists.
- Phase 11 (migration `e2b7d4a9c351`): `documents.source` (`upload` | `drive`, CHECK; old rows are
  uploads), and for a Drive document `source_url`, `source_modified_at` (when Drive says it last
  changed) and `business_unit` (`storage` | `servicenow` | `salesforce` | `bfsi` | `aile` | `other`,
  CHECK; `other` added by migration `d4f1b7e2a930` for material that fits none of the five units).
- Phase 13 (migration `c3e9a5d7f182`, expand only): `documents.folder`, the folder a document came
  from as people read it ("Proposals / BFSI / 2026": a Drive folder link's title and the subfolders
  below it, or a folder chosen from a computer; null for a single file), so the library can group
  it. `document_versions.batch_key`, the import the version came with (`drive:<link id>` for
  everything reached from one person's link, `upload:<id>` for one press of Read; null for a file
  sent on its own). Every job about the version carries it in its payload, and the worker never
  runs two jobs that share it, so a folder is read one file at a time.

### Google Drive links (Phase 11, ADR 0021)

- `drive_sources`: one link a person added, or one found inside a sheet (`found_via_id`, self-FK,
  cascade; `depth` 0 for a person's own). `url`, `kind` (`doc` | `slides` | `sheet` | `file` |
  `folder` | `unsupported`, CHECK), `drive_id` (null for an unsupported link; unique per
  organisation), `business_unit` (CHECK), `title`, `enabled`, `access_state` (`pending` | `ok` |
  `not_shared` | `unsupported` | `error`, CHECK; Google answers the same for a file not shared and a
  wrong link, so both are `not_shared`), `last_checked_at`, `last_status`, `created_by`.
- `drive_files`: one file a link led to (unique per link and Drive id). `state` (`synced` | `skipped`
  | `failed` | `removed` | `excluded` | `waiting`, CHECK; `waiting` from Phase 13: a check found it
  new or changed but stopped before reading it) with a `reason` written for people, `folder_path`
  (Phase 13: the subfolder below the link, "BFSI / 2026"; null at the top), `modified_time`,
  `revision_key` (the revision, or the modified time for Google's own files: what is compared to
  decide whether to read it again), `document_id` (FK, set null on delete), `web_links` (addresses in
  a sheet that are not Drive links, kept as not read) and `extra`. Nothing here is written by a model.
- `drive_access_grants` (migration `f4c1a8e2d703`, dropped by `b5e8c1f3a926`): held a person's
  hour of read-only Google access for one check, from the click until the worker started it.
  Replaced by `drive_connections` (expand on 2026-12-21, then contract).
- `drive_connections` (migration `a7d3e9c2f518`): each person's kept read-only Google permission for
  Drive, Sheets and Slides (`DRIVE_ACCESS=user`), given once so checks never ask again. `user_id`
  (FK to `users`, unique, cascade), `account_email` (whose Google account, checked to be the person's
  own), `permission` (encrypted with `DRIVE_TOKEN_KEY`, which is in `.env`, not the database),
  `scopes`, `last_used_at`, `created_at`, `updated_at`. Kept across sign-outs; deleted (and cancelled
  at Google) when the person is switched off, and deleted when Google no longer accepts it. Never in a
  job payload (that holds `reader_user_id` and `read_as`), never returned by the API, never logged;
  wiped by the test-data reset.

### Knowledge in the Brief (Phase 8d)
`opportunity_offering_matches.knowledge_refs` and `recommendations.knowledge_refs` (JSONB, nullable)
list the passages from our documents the model was shown, each `{label, chunk_id, document_id,
document_name, version, locator, cited}`; `cited` is true when the model's text names the label
(K1, K2...). These are references by id only (no foreign key), so deleting a document leaves the
history readable. `opportunity_offering_matches.knowledge_hash` fingerprints the documents that could
be shown for that offering, so a fit is judged again when they change. Passages about our offerings
are never counted as evidence about a company.

`company_opportunities.suggestion_knowledge_refs` keeps the passages a suggested area's reason or its
offering judgement cited (only cited ones), and `suggestion_prompt_version` the area prompt version
that wrote the reason (G9). Quick Check keeps the passages it was shown inside
`company_snapshots.summary` under `knowledge` (same shape, with `cited`), and its cache fingerprint
includes the library, so a changed library makes a stored look-up stale.

### Summaries and knowledge cards (Phase 8e)
After a version is read, a background job (`summarise_document`, Gemini only) writes:
- `document_summaries`: one row for the whole document (`scope = document`, `position = 0`) and,
  when the file was read in more than one section, one per section (`scope = section`, with a
  `locator` such as "Slide 1 to Slide 6"). `model_used` and `prompt_version` say who wrote it; the
  document row also carries `est_cost_usd`, the estimated cost of every call that summarised the
  version. Replaced when the version is summarised again; removed when the version is read again.
- `knowledge_cards`: short facts drawn from the version, each tied to the passage it came from
  (`chunk_id`, cascade) with the `quote` code checked is in that passage. `kind` is one of
  case_study, capability, result, client, certification, partnership; `confidence` high, medium or
  low. `client` and `industry` are filled only when the passage writes them; `product_id` (set null
  if the offering goes) is the offering the card is about. A person can set `hidden`: the card is
  then never searched or shown to a model, and a re-run that writes the same words keeps it hidden.
  Cards have an `embedding` (HNSW, cosine) and a word index (`tsv` over statement, client and
  industry) so they are searched like passages; the flows see the best cards first. The client,
  industry and offering columns are kept so a graph of who-we-did-what-for can be built later.
- `offering_proposals` with `origin = document` and `document_id` (set null when the document is
  deleted): a better description for an offering, drawn from the cards about it, waiting for review
  with the facts it used in `source_excerpt` and any unbacked figure in `grounding_flags`. Approving
  one changes the description only. The website sync never touches these; a proposal rejected for
  the same facts (`content_hash`) is not asked again.
- `document_audit.action` also records `card_hidden`, `card_shown` and `summarise`.

The fingerprint of the library used by fit and Quick Check includes the visible cards of each
current version, so hiding a card or new cards make those results stale; a library with no cards
keeps the fingerprint it had before Phase 8e.
