@echo off
chcp 65001 >nul
REM kunai 一键环境自检（只检测+提示，不自动安装依赖）
cd /d "%~dp0.."

rem 与「点我运行.bat」同一套解释器选择逻辑：优先 webapp\.venv
set "PY="
if exist "%~dp0..\.venv\Scripts\python.exe" set "PY=%~dp0..\.venv\Scripts\python.exe"
if not defined PY if exist "%~dp0..\..\.venv_pnp\Scripts\python.exe" set "PY=%~dp0..\..\.venv_pnp\Scripts\python.exe"
if not defined PY if exist "%~dp0..\..\.venv\Scripts\python.exe" set "PY=%~dp0..\..\.venv\Scripts\python.exe"
if not defined PY set "PY=python"

"%PY%" -c "print(1)" >nul 2>&1
if errorlevel 1 (
  echo [ERROR] 找不到能用的 Python：%PY%
  echo         请先双击运行  scripts\setup_env.bat  建环境并装依赖。
  echo.
  pause
  exit /b 1
)

echo 解释器：%PY%
echo.
"%PY%" -m app.env_check --console
echo.
echo 若需要安装缺失依赖，请根据上方建议手动执行 pip install ... 命令。
pause
