@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0env\setup_env.ps1" %*
exit /b %ERRORLEVEL%
