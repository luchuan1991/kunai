@echo off
setlocal
cd /d "%~dp0"

rem 解释器：就绪标记（env\setup_env.ps1 写）> webapp\.venv > PATH 上的 python。
rem PATH 上的 python 在没装官方 Python 的机器上是 WindowsApps 商店占位符，不能当首选。
set "PY="
set "STATE=%~dp0webapp\var\env_ready.json"
if exist "%STATE%" (
  for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command "try { (Get-Content -Raw -Encoding UTF8 '%STATE%' | ConvertFrom-Json).python } catch { }"`) do set "PY=%%P"
)
if defined PY if not exist "%PY%" set "PY="
if not defined PY if exist "%~dp0webapp\.venv\Scripts\python.exe" set "PY=%~dp0webapp\.venv\Scripts\python.exe"
if not defined PY set "PY=python"

if "%~1"=="" goto doctor
if /I "%~1"=="doctor" goto doctor
if /I "%~1"=="compute" goto compute
echo Unknown command: %1
echo Usage: kunai [doctor^|compute ...]
echo        kunai compute doctor
echo        kunai compute set autodl --token 你的Token
exit /b 1

:doctor
"%PY%" "%~dp0doctor.py"
exit /b %ERRORLEVEL%

:compute
rem 去掉第一个参数（compute），其余原样转给 compute.py。
rem cmd 没有「shift 之后 %* 跟着变」的语义，所以显式展开到第 9 个参数。
"%PY%" "%~dp0compute.py" %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%
