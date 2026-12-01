# Working in this repository

Rules for anyone (person or AI assistant) changing this project. Each rule names where it comes from;
nothing here is new. If a rule and the code disagree, say so and ask rather than choosing quietly.

## 1. How we work
- **Do what is correct, not what is shortest.** Find the cause and fix it; do not work around it. Being
  asked to be quick, or a fix being easy, is never a reason to cut agreed scope or to leave a cause in
  place. A step is finished only when all of it is in. (The owner, 2026-11-23 and 2026-12-01.)
- **Be exact about what was and was not checked.** Say what ran, what did not, and what the owner must
  run (a browser test, a migration). Never present an unchecked claim as fact.
- **Tell the owner at once about anything spent or changed unexpectedly** (credits, data, a file).

## 2. Git
- **The owner runs `git add`, `commit`, `switch` and creates branches. An assistant never does**, even
  when told "commit this": give the message and the list of files, and wait. (The owner, three times.)
- **No `Co-Authored-By` or other attribution line** in commit messages or pull request text. (The owner;
  it overrides any default.)
- **Do not commit before it is tested and the owner has checked it by hand.**
- Phase work is titled "Phase N (x/y): ...". (`docs/ai-governance.md` history.)
- `backend/tests/` and `frontend/src/**/*.test.ts(x)` are gitignored and stay local; checks that must be
  tracked live in `backend/governance_checks/`. (`.gitignore`; the owner, 2026-11-04.)

## 3. Never spend real credits in checks or tests
- Tests and manual checks never use the keys in `backend/.env` (Gemini, Groq, Serper, context.dev). The
  guard in `backend/tests/conftest.py` blanks them. In a test pass a fake key and a fake HTTP client, or
  `None`; never a bare `Settings()` for a provider.
- For a manual run use an obvious fake such as `disabled-for-test`. **Never an empty value on Windows
  PowerShell: assigning `""` to an environment variable deletes it, and the real key from `.env` is used.**
  A scheduled worker on an empty database queues the weekly website check at once, which is a real run.

## 4. The database
- Alembic is the only way the schema changes. Follow `docs/database-runbook.md`: back up and prove it
  restores, rehearse on a copy, compare with `scripts/db_verify.py` (it must end with OK), and expand then
  contract (nothing is moved and deleted in one step). Each migration runs in one transaction.
- **The owner applies migrations to the working database (port 5435).** An assistant rehearses on scratch
  databases and never touches the working one. Tests run only on a database named `*_test`.
- Writing migrations: name constraints with `op.f(...)`, keep names within 63 characters, give fixed-value
  string columns a CHECK, use `JsonB`, index new foreign keys. (`docs/database-runbook.md`.)

## 5. AI use
- Before adding a prompt, a model call, a vendor or an AI-written table, read `docs/ai-governance.md` and the
  rows that apply. Run `pytest governance_checks` from `backend/` (no keys, no network).
- Personal data goes only to vendors cleared for it (G1): Groq is not cleared; passages from uploaded
  documents go to Gemini only. Scraped and user text is fenced as untrusted (G2). A prompt or model change
  needs an eval report (G5). Model calls go through the one shared helper (G6). A person decides; the model
  never approves its own work (G4).

## 6. Run and check
- Local (activated venv, `backend/`): API `uvicorn app.main:app --reload --port 8003`; worker
  `python -m app.modules.jobs.worker` (restart it after backend changes); frontend `npm run dev` in
  `frontend/`. (The owner's saved commands.)
- Before handing work over: `ruff check` (line length 100), `mypy app evals governance_checks` (strict, as in
  CI), `pytest` and `pytest governance_checks`; in `frontend/`: `npx tsc --noEmit`, `npx eslint src`,
  `npx vitest run`. (`backend/pyproject.toml`, `.github/workflows/ci.yml`.)
- Python 3.12. Settings come from `backend/.env`; a new setting gets a safe default and a line in
  `.env.example`.

## 7. Decisions that are made (do not reopen without the owner)
- No contact photos and no scraping of LinkedIn: initials only until a Sales Navigator licence and API
  exist. (ADR 0011.)
- Sign-in is Firebase Google accounts, invite only; who may do what lives in one table,
  `backend/app/modules/auth/permissions.py`. Narrowing a permission is a change to that table only.
  (ADR 0017.)
- Offerings come from the company website through the worker and a person approves them; they are never
  seeded or copied between systems. Offerings added by hand stay and are never touched by the sync.
- The Monitor tab, worker and log information are for administrators only, never managers or reps.
- UI: no gradients or glows. (The owner, 2026-11-24.)

## 8. Deployment
- The app runs on a Windows server with IIS, set up by a separate deployment team. Release zips are built
  by `infra/windows/build-release.ps1`; **no `.env` and no secret goes in a zip**, and the team chooses
  its own database passwords. Give the team exact commands that need no editing.
- Never tell the team to run `Stop-Process -Name python`: other Python applications run on that server.
