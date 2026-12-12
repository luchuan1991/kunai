@echo off
chcp 65001 >nul
REM kunai 自动更新：git pull + 依赖比对提示（不自动装）
cd /d "%~dp0.."

echo [1/2] 拉取最新代码...
git pull
if errorlevel 1 (
    echo git pull 失败，请检查网络或本地改动后重试。
    pause
    exit /b 1
)

echo.
echo [2/2] 依赖比对（只提示，不自动安装）...
set "PY="
if exist "%~dp0..\.venv\Scripts\python.exe" set "PY=%~dp0..\.venv\Scripts\python.exe"
if not defined PY if exist "%~dp0..\..\.venv\Scripts\python.exe" set "PY=%~dp0..\..\.venv\Scripts\python.exe"
if not defined PY set "PY=python"
"%PY%" -m app.env_check --console

echo.
echo 更新完成。若上方提示「缺失依赖」或「版本落后」，请手动执行对应 pip install 命令。
pause
