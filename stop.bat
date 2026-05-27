@echo off
REM Stop any uvicorn / waitress / python serving NPI on the configured port.
setlocal enabledelayedexpansion
cd /d "%~dp0"

REM Default port; override by passing a port number: stop.bat 7180
set "PORT=%~1"
if "%PORT%"=="" set "PORT=7180"

echo Searching for processes listening on port %PORT% ...
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":%PORT% " ^| findstr LISTENING') do (
    echo Killing PID %%P
    taskkill /PID %%P /F
)
endlocal
