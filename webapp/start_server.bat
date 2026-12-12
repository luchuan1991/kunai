@echo off
chcp 65001 >nul 2>&1
setlocal EnableExtensions
title kunai - starting

rem =====================================================================
rem  Double-click launcher. Starts the kunai server (if not already up),
rem  waits for it to answer, then opens the portal.
rem
rem  Keep ALL comments in English: cmd.exe parses this file in the OEM code
rem  page, before chcp takes effect, so Chinese comments turn to garbage.
rem
rem  The actual process spawning lives in launch_server.py, not here.
rem  Reason: cmd's start /b and PowerShell's Start-Process both keep the
rem  child inside the launching session; when a parent console or an agent
rem  session goes away, the server dies with it. That produced a long
rem  series of "it stopped again" reports. launch_server.py uses
rem  DETACHED_PROCESS + CREATE_NEW_PROCESS_GROUP, which has no parent
rem  console and survives everything short of a reboot.
rem =====================================================================

cd /d "%~dp0"

set "PORT=8000"
set "URL=http://127.0.0.1:%PORT%/portal.html"
set "PY=%~dp0.venv\Scripts\python.exe"

echo.
echo   ===============================================
echo     kunai  medical AI platform
echo   ===============================================
echo.

if not exist "%PY%" (
    echo   .venv not found - falling back to python from PATH
    set "PY=python"
)

echo   Starting the service in the background ...
"%PY%" launch_server.py
if errorlevel 1 goto :fail

echo.
echo   Opening the portal ...
start "" "%URL%"
title kunai - running on %PORT%
echo.
echo   Portal : %URL%
echo   Log    : %~dp0var\kunai_server.log
echo.
echo   You can close this window; the service keeps running.
echo   To stop it, run stop_server.bat.
ping -n 6 127.0.0.1 >nul 2>&1
exit /b 0

:fail
echo.
echo   The service did not start. Try running it visibly:
echo       cd /d "%~dp0"
echo       "%PY%" run.py --host 127.0.0.1 --port %PORT%
echo.
echo   Log: %~dp0var\kunai_server.log
echo.
pause
exit /b 1
