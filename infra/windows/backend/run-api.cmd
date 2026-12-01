@echo off
rem Starts the Sales Intelligence API. Run it as a Windows service (or scheduled task) under the
rem service account. It must start from the backend folder, because the settings file (.env) is
rem read from the folder the program starts in. Listens on this server only; IIS forwards /api here.
rem
rem Python is found in this order: the SI_PYTHON setting (the full path to python.exe), a .venv
rem folder here, then the "py" launcher. To start it by hand from a console, send the output to a
rem file so that clicking in the window can never freeze it:
rem   cmd /c ".\run-api.cmd >> logs\api.log 2>&1"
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
set "LOGCFG="
if exist "uvicorn-log.json" set "LOGCFG=--log-config uvicorn-log.json"
"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8007 %LOGCFG%
