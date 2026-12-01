@echo off
rem The background worker for a scheduler. Add THIS FILE to the Windows Task Scheduler (or the
rem team's own scheduler) to run every 1 minute, repeating forever, with these settings:
rem   - start in the backend folder (the folder this file is in)
rem   - do not start a new instance if one is already running
rem   - stop the task if it runs longer than 3 hours
rem   - run whether or not anyone is logged on
rem Each run works for about a minute and then ends; the next run starts a minute after. A hung
rem or crashed run is replaced within a minute, and two can never work at the same time (the
rem database allows only one). Anything a dead run left unfinished is put back in the queue.
rem
rem Console output goes to logs\worker-console.log (the application writes its own logs\worker.log). Python is found in this order: SI_PYTHON (the full path to
rem python.exe), a .venv folder here, then the "py" launcher. SI_WORKER_BUDGET changes the 55
rem seconds a run spends taking jobs.
cd /d "%~dp0"
if not exist logs mkdir logs
set "PY="
if defined SI_PYTHON set "PY=%SI_PYTHON%"
if not defined PY if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY set "PY=py"
if not defined SI_WORKER_BUDGET set "SI_WORKER_BUDGET=55"
if /i "%PY%"=="py" (
  where py >nul 2>nul
  if errorlevel 1 (
    echo %date% %time% Python was not found. Install Python 3.12, or set SI_PYTHON to the full path of python.exe.>> logs\worker-console.log
    exit /b 1
  )
)
"%PY%" -m app.modules.jobs.worker --budget-seconds %SI_WORKER_BUDGET% >> logs\worker-console.log 2>&1
exit /b %errorlevel%
