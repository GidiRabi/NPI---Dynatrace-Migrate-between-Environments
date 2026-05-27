@echo off
REM ===========================================================================
REM  Register the "NPI" task in Task Scheduler so it starts at boot under SYSTEM.
REM  Run this once, as Administrator, on the target server.
REM ===========================================================================
setlocal
cd /d "%~dp0\.."

set "TASK_NAME=NPI"
set "BAT=%CD%\run.bat"

echo Registering task %TASK_NAME% -> %BAT%
schtasks /Create /TN "%TASK_NAME%" /TR "\"%BAT%\"" /SC ONSTART /RU SYSTEM /RL HIGHEST /F
if errorlevel 1 (
    echo Failed to register task. Run this script as Administrator.
    exit /b 1
)

echo.
echo Task registered. To start it now without rebooting:
echo     schtasks /Run /TN "%TASK_NAME%"
echo To stop it:
echo     schtasks /End /TN "%TASK_NAME%"
echo To remove it:
echo     schtasks /Delete /TN "%TASK_NAME%" /F
echo.
endlocal
