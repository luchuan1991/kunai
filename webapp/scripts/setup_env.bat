@echo off
setlocal EnableExtensions EnableDelayedExpansion
title kunai 环境安装（创建 webapp\.venv 并装依赖）
cd /d "%~dp0.."

rem ============================================================
rem  kunai 平台 · 一键环境安装
rem  用法：双击运行，或 setup_env.bat [镜像源URL]
rem  做三件事：1) 找个"真"的 Python（跳过微软商店占位符）
rem            2) 在 webapp\.venv 建虚拟环境（不动系统 Python）
rem            3) 装核心 + 统计 + 基础 ML 依赖
rem  不装 torch：体积 2GB+ 且本地多为 UI 调试用，按需另装（末尾有提示）
rem ============================================================

echo ==========================================
echo   kunai 医学AI平台 · 环境安装
echo ==========================================
echo.

for %%i in ("%~dp0..\.venv") do set "VENV=%%~fi"
set "VPY=%VENV%\Scripts\python.exe"
set "INDEX=%~1"

if exist "%VPY%" (
    echo [1/3] 复用已有虚拟环境：%VENV%
    goto deps
)

echo [1/3] 查找可用的 Python 3.10+ ...
set "BASE="

rem ① py 启动器（官方安装器默认会装，最可靠）
where py >nul 2>&1
if not errorlevel 1 (
    for /f "delims=" %%i in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "BASE=%%i"
)

rem ② 常见安装位置
if not defined BASE call :try "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not defined BASE call :try "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined BASE call :try "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not defined BASE call :try "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
if not defined BASE call :try "C:\Python313\python.exe"
if not defined BASE call :try "C:\Python312\python.exe"
if not defined BASE call :try "C:\Python311\python.exe"

rem ③ PATH 里的 python（必须能真正执行；微软商店的 python.exe 是占位符，跑不通）
if not defined BASE (
    for /f "delims=" %%i in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "BASE=%%i"
)

if not defined BASE (
    echo.
    echo [ERROR] 没找到可用的 Python 3.10+。
    echo         微软商店的 python.exe 只是占位符，不能拿来建环境。
    echo         请先装官方 Python：https://www.python.org/downloads/windows/
    echo         安装时务必勾选 "Add python.exe to PATH"，然后重新双击本脚本。
    echo.
    pause
    exit /b 1
)

echo       用：%BASE%
"%BASE%" -c "import sys;sys.exit(0 if sys.version_info>=(3,10) else 1)"
if errorlevel 1 (
    echo [ERROR] %BASE% 版本低于 3.10，请装 3.11 或以上。
    pause
    exit /b 1
)

echo [2/3] 创建虚拟环境：%VENV%
"%BASE%" -m venv "%VENV%"
if errorlevel 1 (
    echo [ERROR] venv 创建失败。若提示 ensurepip 缺失，请重装官方 Python（勿用精简版）。
    pause
    exit /b 1
)

:deps
echo [3/3] 安装依赖（首次约 3-8 分钟，取决于网速）...
set "PIP=%VPY% -m pip"
if defined INDEX (
    echo       指定源：%INDEX%
    %VPY% -m pip install --index-url %INDEX% --upgrade pip -q
    if errorlevel 1 goto pipfail
    %VPY% -m pip install --index-url %INDEX% "fastapi>=0.100" "uvicorn[standard]>=0.23" "pyyaml>=6.0" "python-multipart>=0.0.5" "pandas>=2.0" "numpy>=1.23" "openpyxl>=3.1" "XlsxWriter>=3.1" "python-docx>=1.1.0" scipy statsmodels lifelines matplotlib seaborn scikit-learn networkx requests tqdm rdkit
) else (
    %VPY% -m pip install --upgrade pip -q
    if errorlevel 1 goto pipfail
    %VPY% -m pip install "fastapi>=0.100" "uvicorn[standard]>=0.23" "pyyaml>=6.0" "python-multipart>=0.0.5" "pandas>=2.0" "numpy>=1.23" "openpyxl>=3.1" "XlsxWriter>=3.1" "python-docx>=1.1.0" scipy statsmodels lifelines matplotlib seaborn scikit-learn networkx requests tqdm rdkit
)
if errorlevel 1 goto pipfail

echo.
echo 校验...
%VPY% -c "import fastapi, uvicorn, yaml, pandas, numpy, openpyxl, xlsxwriter, docx, scipy, sklearn, networkx, rdkit; print('依赖齐全')"
if errorlevel 1 (
    echo [WARN] 部分依赖仍缺失，请看上面的报错。
    pause
    exit /b 1
)

echo.
echo ==========================================
echo   完成。现在双击 webapp\点我运行.bat 启动平台
echo ==========================================
echo.
echo 说明：
echo   · 本脚本只在 webapp\.venv 里装包，不改系统 Python
echo   · 未装 torch：G1-G4、G6-G12 需要它，缺失时前端会提示"需要 torch"
echo     CPU 版可手动装（约 250MB）：
echo       %VPY% -m pip install torch --index-url https://download.pytorch.org/whl/cpu
echo     昇腾 NPU 上请按 requirements-npu.txt 的顺序装 torch + torch_npu
echo.
pause
exit /b 0

:pipfail
echo.
echo [ERROR] 依赖安装失败。常见原因与对策：
echo   1. 网络不通 / 公司代理：换国内源重跑，例如
echo        setup_env.bat https://pypi.tuna.tsinghua.edu.cn/simple
echo   2. SSL 证书被拦：加 --trusted-host pypi.tuna.tsinghua.edu.cn
echo   3. 磁盘空间不足：至少留 2GB
echo.
pause
exit /b 1

:try
if not defined BASE if exist "%~1" (
    "%~1" -c "import sys;sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1
    if not errorlevel 1 set "BASE=%~1"
)
exit /b 0
