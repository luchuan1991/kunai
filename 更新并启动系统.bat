@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0env\update_and_launch.ps1" %*
exit /b %ERRORLEVEL%
