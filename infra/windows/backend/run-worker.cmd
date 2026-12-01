@echo off
rem Starts the Sales Intelligence background worker as one long-running process (research, drafts,
rem document processing). Run exactly one copy, from the backend folder (the settings file .env is
rem read from the folder it starts in). For a server, prefer run-worker-once.cmd in a scheduler.
rem
rem Python is found in this order: the SI_PYTHON setting (the full path to python.exe), a .venv
rem folder here, then the "py" launcher.
cd /d "%~dp0"
set "PY="
if defined SI_PYTHON set "PY=%SI_PYTHON%"
if not defined PY if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY set "PY=py"
if /i "%PY%"=="py" (
  where py >nul 2>nul
  if errorlevel 1 (
    echo Python was not found. Install Python 3.12, or set SI_PYTHON to the full path of python.exe.
    exit /b 1
  )
)
"%PY%" -m app.modules.jobs.worker
