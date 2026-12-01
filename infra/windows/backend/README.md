# Sales Intelligence back end: install on Windows Server (IIS)

The API and the background worker, at **https://salesintelligenceapi.creatingwow.in**. IIS handles
HTTPS and forwards every request to the API, which listens only on `127.0.0.1:8007` on the server. The
worker runs research, drafts and document processing in the background. Both run as background
services under the built-in LocalService account.

## What the server needs (IT, once)
| Item | Notes |
|---|---|
| Python 3.12 (64-bit) | Installed for all users, "Add python.exe to PATH" ticked. `python --version` must say 3.12. |
| PostgreSQL 16 (64-bit) | Port 5432, listening on localhost only. |
| pgvector | A PostgreSQL extension; see "pgvector" below. |
| IIS with **URL Rewrite** and **Application Request Routing (ARR)** | Microsoft downloads. The installer switches the ARR proxy on. |
| HTTPS certificate | For `salesintelligenceapi.creatingwow.in` (or a wildcard `*.creatingwow.in`) in LocalMachine\My. Note its thumbprint. |
| DNS | `salesintelligenceapi.creatingwow.in` pointing to this server (144.79.8.190). |
| Outbound HTTPS (443) | To the AI model and search services, Google (sign-in keys) and public websites. |
| NSSM (optional, recommended) | Free service wrapper (nssm.cc). Put `nssm.exe` on PATH or in this folder. Without it the installer uses Task Scheduler instead. |

Ports 8007 and 5432 must **not** be opened in the firewall; only 443.

### pgvector
On Windows pgvector is compiled from source. Install Visual Studio Build Tools with the "Desktop
development with C++" workload, and Git, then open **x64 Native Tools Command Prompt for VS** as
administrator:

```bat
set "PGROOT=C:\Program Files\PostgreSQL\16"
cd %TEMP%
git clone --branch v0.8.0 https://github.com/pgvector/pgvector.git
cd pgvector
nmake /F Makefile.win
nmake /F Makefile.win install
```

## Install

Copy this whole folder to the server, open an **elevated PowerShell** in it, and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass

# 1. Once: in .env, replace PUT_OWNER_PASSWORD_HERE and PUT_APP_PASSWORD_HERE with two passwords you
#    choose (letters and numbers only, 12+ characters). Then set up the whole database in one go; it
#    asks only for the postgres password, is safe to run again, and says OK or PROBLEM at each step.
notepad .env
powershell -ExecutionPolicy Bypass -File .\setup-database.ps1

# 2. First run: copies the files to C:\SalesIntelligence\backend and creates .env, then stops.
.\install-backend.ps1 -CertThumbprint <certificate-thumbprint>

# 3. Fill in the settings (the Sales Intelligence team supplies the keys and values).
notepad C:\SalesIntelligence\backend\.env

# 4. Run it again: packages, tables, services, IIS site, daily backup, and a health check.
.\install-backend.ps1 -CertThumbprint <certificate-thumbprint>
```

Options: `-HostName`, `-InstallPath`, `-ApiSitePath`, `-ApiSiteName`, `-PgBin`, `-BackupTime`.

What step 4 sets up:
- Services **SalesIntelApi** and **SalesIntelWorker** (or scheduled tasks of the same names), starting
  with Windows and restarting after a failure. Output in `C:\SalesIntelligence\backend\logs\api.log`
  and `worker.log`.
- IIS site **SalesIntelligenceApi** for the API hostname.
- Scheduled task **SalesIntelBackup**, daily, writing to `C:\SalesIntelligence\backend\logs\backups`
  (newest 14 kept). **Copy that folder off the server** with your usual backup tool: the database is the
  only copy of uploaded documents.

## Database scripts

`setup-database.ps1` runs all of this for you and is the recommended way. The `db` folder has the same
setup as plain SQL, for reference or for running by hand. Run them in order, after the passwords in
`.env` are filled in: the scripts hold no passwords, psql passes them in from `.env`.

| File | Run as | Connected to | What it does |
|---|---|---|---|
| `01-create-role-and-database.sql` | `postgres` (superuser) | `postgres` | Owner login `sales_intel` and database `sales_intel` |
| `02-extensions.sql` | `postgres` | `sales_intel` | `vector` (pgvector), `pg_trgm`, `pg_stat_statements`; then restart PostgreSQL |
| `03-schema.sql` | `sales_intel` (owner) | `sales_intel` | All tables, indexes and constraints, the one starting row, and the version stamp |
| `04-app-login.sql` | `postgres` | `sales_intel` | Login `sales_intel_app` for the running application: read and write rows only |

With psql, from `C:\SalesIntelligence\backend` (each `postgres` step asks for the superuser password):

```powershell
$psql = (Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\psql.exe" | Select-Object -Last 1).FullName
$ownerPw = (Select-String .env -Pattern '^MIGRATION_DATABASE_URL=postgresql\+asyncpg://sales_intel:([^@]+)@').Matches[0].Groups[1].Value
$appPw   = (Select-String .env -Pattern '^DATABASE_URL=postgresql\+asyncpg://sales_intel_app:([^@]+)@').Matches[0].Groups[1].Value

& $psql -U postgres -h localhost -d postgres    -v ON_ERROR_STOP=1 -v owner_password=$ownerPw -f db\01-create-role-and-database.sql
& $psql -U postgres -h localhost -d sales_intel -v ON_ERROR_STOP=1 -f db\02-extensions.sql
Restart-Service (Get-Service postgresql*).Name
$env:PGPASSWORD = $ownerPw
& $psql -U sales_intel -h localhost -d sales_intel -v ON_ERROR_STOP=1 -f db\03-schema.sql
Remove-Item Env:\PGPASSWORD
& $psql -U postgres -h localhost -d sales_intel -v ON_ERROR_STOP=1 -v app_password=$appPw -f db\04-app-login.sql
```

`03-schema.sql` is optional: `install-backend.ps1` (or `python -m alembic upgrade head`) creates the
same tables. Use one or the other. Either way, later releases update the tables with
`python -m alembic upgrade head`, which the installer runs. pgvector must be installed on the server
before step 02: `SELECT * FROM pg_available_extensions WHERE name = 'vector';` must return a row.

## The same steps by hand (instead of install-backend.ps1)

Everything runs from the backend folder, `C:\SalesIntelligence\backend`. The settings file `.env` is
read from the folder a program starts in, so the API and the **worker must both start from there**.

```powershell
cd C:\SalesIntelligence\backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt   # the exact package versions
Copy-Item env.template .env; notepad .env                     # fill in every value
.venv\Scripts\python.exe -m alembic upgrade head              # create or update the tables

# The two programs that must both be running (each in its own service or window):
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8007   # the API   (run-api.cmd)
.venv\Scripts\python.exe -m app.modules.jobs.worker                              # the worker (run-worker.cmd)
```

**Python.** The `.cmd` files find Python in this order: the `SI_PYTHON` setting (the full path to
`python.exe`), a `.venv` folder next to them, then the `py` launcher. On a server without a `.venv`,
nothing needs to be set if `py` works for the account that runs them.

## Starting the programs by hand (how the team runs them now)

Two programs run, each in its own window, both started **from the backend folder** (the settings file
`.env` is read from the folder a program starts in):

```powershell
cd D:\InfoBeans\Services\Sales-Intelligencebackend\sales-intelligence-backend
py -m uvicorn app.main:app --host 127.0.0.1 --port 8007      # window 1: the API
py -m app.modules.jobs.worker                                  # window 2: the worker
```

- **Stop the old ones first** (Ctrl+C in their windows) when updating. An old worker takes no database
  lock, so an old and a new worker running together would both take jobs. Never use
  `Stop-Process -Name python`: other Python applications run on this server.
- **Turn off QuickEdit Mode in both windows** (right-click the title bar, Properties, untick QuickEdit
  Mode, OK). With it on, a click inside a console window pauses the program the next time it prints a
  line, and the API then stops answering, even `/health`, until a key is pressed.
- **Logs:** with `LOG_TO_FILE=true` in `.env` (it is in `env.template`; add the line to an existing
  `.env`) each program also writes its own log file, `logs\api.log` and `logs\worker.log` (10 MB each,
  5 older files kept). The Monitor tab's Console shows them. Nothing needs to be redirected.
- The worker has no web address; it picks up background work (research runs, drafts, document
  processing) from the database. If it is not running, those jobs wait as "queued". Exactly one worker
  runs at a time (the database enforces it) and it runs up to four jobs at once, at most two of them
  long ones, so a long job never holds up a quick one. `WORKER_MAX_CONCURRENT_JOBS` and
  `WORKER_MAX_LONG_JOBS` in `.env` change that; `WORKER_MAX_CONCURRENT_JOBS=1` runs one at a time.

**The Monitor tab (administrators only).** Configure, Monitor: Overview (is the API, database and
worker running, what the worker is doing, how long jobs wait, how the AI services did in the last
hour), Jobs, Errors (grouped, last 7 days) and a read-only Console that follows `logs\api.log` and
`logs\worker.log` with keys, passwords and email addresses hidden. Managers and reps do not see it.
Administrators also see a red banner when the worker is not running or jobs are stuck.

**Starter data.** A new system gets the starter role categories automatically the first time the
worker starts (once; a category an administrator deletes is not put back, and one added by hand is not
duplicated). Offerings are never copied: the worker reads the website and a person approves. To do it
by hand: `py -m app.modules.seed`.

## Later, optional: the worker and an alert check from a scheduler

Not needed today. When the programs are to run without any window, these two files can be added to the
Windows Task Scheduler (or the team's own scheduler).

**The worker: `run-worker-once.cmd`**, every 1 minute, repeating forever, start in the backend folder, do
not start a new instance if one is running, stop after 3 hours, run whether or not anyone is logged on.
Each run works for about a minute and ends; the next starts a minute later. A hung or crashed run is
replaced within a minute, and any job a dead run left unfinished is put back in the queue. Its console
output goes to `logs\worker-console.log` (the application writes its own `logs\worker.log`). If
`SI_PYTHON` is needed (a scheduler account such as SYSTEM often cannot see a per-user Python), set it as a
machine environment variable. Do not also run a worker by hand.

```bat
schtasks /Create /TN "SalesIntelWorker" /SC MINUTE /MO 1 /RU SYSTEM /RL HIGHEST /F /TR "D:\InfoBeans\Services\Sales-Intelligencebackend\sales-intelligence-backend\run-worker-once.cmd"
```

**The alert check: `run-monitor-once.cmd`**, every 5 minutes (stop after 10 minutes). It checks that the
API answers, that the database answers, and that the worker is alive and the queue is moving. If
`ALERT_EMAIL_TO` and the `SMTP_*` settings are filled in `.env` (the mail server details come from IT),
it emails the administrators once when something goes down, once when it is back, and a reminder every
6 hours in between; with them empty it sends nothing and the red banner in the app still works. Its
console output goes to `logs\monitor-console.log`. It is a separate program on purpose: it still works
when the API or the worker is what has stopped.

```bat
schtasks /Create /TN "SalesIntelMonitor" /SC MINUTE /MO 5 /RU SYSTEM /RL HIGHEST /F /TR "D:\InfoBeans\Services\Sales-Intelligencebackend\sales-intelligence-backend\run-monitor-once.cmd"
```

## Updating to a new release
After the new files are in place, run `py -m alembic upgrade head` once from the backend folder (it only
adds tables or columns, never changes or removes existing data) after taking a backup, as below.

Copy the new back-end folder to the server and run `.\install-backend.ps1 -CertThumbprint <thumbprint>`
again. It stops the services, replaces the application, keeps `.env`, `.venv` and `logs`, applies any
database changes and starts the services. Run a backup first
(`C:\SalesIntelligence\backend\.venv\Scripts\python.exe scripts\db_backup.py --local backup` from the
install folder).

## Day to day
```powershell
Get-Service SalesIntelApi, SalesIntelWorker              # or: Get-ScheduledTask SalesIntel*
Restart-Service SalesIntelApi, SalesIntelWorker
Invoke-RestMethod https://salesintelligenceapi.creatingwow.in/api/v1/health
Get-Content C:\SalesIntelligence\backend\logs\api.log -Tail 50
```

## If something is wrong
| Symptom | Check |
|---|---|
| Service stops at once | `logs\api.log` or `logs\worker.log`; most often a wrong value in `.env` |
| `alembic upgrade head` fails on an extension | `setup-database.ps1` (or `db\02-extensions.sql`) was not run, or pgvector is not installed |
| Installer says the DATABASE_URL login cannot read the tables | `sales_intel_app` was not created (step 04), or its password differs from `.env` |
| `https://.../api/v1/health` gives 502 | The API service is not running, or the ARR proxy is off |
| The front end says the server is offline | `CORS_ALLOWED_ORIGINS` in `.env` must be exactly `https://salesintelligence.creatingwow.in` |
| Sign-in fails with "not configured" | `FIREBASE_PROJECT_ID` is empty in `.env` |
