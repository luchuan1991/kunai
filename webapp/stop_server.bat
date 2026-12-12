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

set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

echo.
echo   Stopping kunai ...
"%PY%" launch_server.py --stop

echo.
ping -n 3 127.0.0.1 >nul 2>&1
exit /b 0
