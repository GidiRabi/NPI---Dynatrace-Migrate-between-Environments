@echo off
REM ===========================================================================
REM  NPI launcher. Used by Task Scheduler "At startup" or run manually.
REM  Logs go to logs\app.log (rotating) + logs\stdout.log via this batch.
REM ===========================================================================
setlocal
cd /d "%~dp0"

REM Pick the Python interpreter. Use a portable embedded Python if you bundled one,
REM otherwise fall back to the system Python.
set "PY_EMBED=%~dp0python\python.exe"
if exist "%PY_EMBED%" (
    set "PY=%PY_EMBED%"
) else (
    set "PY=python"
)

echo [%date% %time%] Starting NPI via %PY% ... >> logs\stdout.log
"%PY%" run.py >> logs\stdout.log 2>&1

endlocal
