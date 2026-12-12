@echo off
chcp 65001 >nul 2>&1
setlocal EnableExtensions
title kunai - stopping

rem =====================================================================
rem  Stops the kunai service. Delegates to launch_server.py --stop, which
rem  kills the recorded PID and then whoever owns the port (those two are
rem  not always the same process: the server binds the port from a child).
rem =====================================================================

cd /d "%~dp0"

rem Interpreter: ready marker > .venv > PATH (same order as start_server.bat).
set "PY="
set "STATE=%~dp0var\env_ready.json"
if exist "%STATE%" (
  for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "try { (Get-Content -Raw -Encoding UTF8 '%STATE%' | ConvertFrom-Json).python } catch { }"`) do set "PY=%%P"
)
if defined PY if not exist "%PY%" set "PY="
if not defined PY if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if not defined PY set "PY=python"

echo.
echo   Stopping kunai ...
"%PY%" launch_server.py --stop

echo.
ping -n 3 127.0.0.1 >nul 2>&1
exit /b 0
