@echo off
rem The alert check, for a scheduler. Add THIS FILE to the Windows Task Scheduler (or the team's own
rem scheduler) to run every 5 minutes, repeating forever, with these settings:
rem   - start in the backend folder (the folder this file is in)
rem   - do not start a new instance if one is already running
rem   - stop the task if it runs longer than 10 minutes
rem   - run whether or not anyone is logged on
rem Each run checks that the API answers, that the database answers, and that the background worker
rem is alive and the queue is moving. It emails the addresses in ALERT_EMAIL_TO (see the README) once
rem when something goes down, once when it is back, and a reminder every 6 hours in between. It is a
rem separate program on purpose: it still works when the API or the worker is what has stopped.
rem
rem Console output goes to logs\monitor-console.log (the application writes its own logs\monitor.log). Python is found in this order: SI_PYTHON (the full path to
rem python.exe), a .venv folder here, then the "py" launcher.
cd /d "%~dp0"
if not exist logs mkdir logs
set "PY="
if defined SI_PYTHON set "PY=%SI_PYTHON%"
if not defined PY if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY set "PY=py"
if /i "%PY%"=="py" (
  where py >nul 2>nul
  if errorlevel 1 (
    echo %date% %time% Python was not found. Install Python 3.12, or set SI_PYTHON to the full path of python.exe.>> logs\monitor-console.log
    exit /b 1
  )
)
"%PY%" -m app.modules.monitor >> logs\monitor-console.log 2>&1
exit /b %errorlevel%
