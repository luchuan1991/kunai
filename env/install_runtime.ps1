<#
.SYNOPSIS
    一键预装 kunai 统一科研运行时（Python 科学计算栈 + R + LaTeX 探测）。

.DESCRIPTION
    - Python：在 webapp/.venv 里补装统计/绘图/建模库（复用已装环境，不另建 venv）。
    - R / LaTeX：只探测与给出安装指引（自动装系统级软件需管理员权限，脚本不强装）。
    - 装完跑 kunairuntime 的 doctor 体检，输出三引擎 + 设备状态。

.PARAMETER Full
    加装体积较大的机器学习库（xgboost/lightgbm/shap）。

.PARAMETER Mirror
    pip 镜像源，默认清华。

.EXAMPLE
    .\env\install_runtime.ps1
    .\env\install_runtime.ps1 -Full
#>
param(
    [switch]$Full,
    [string]$Mirror = "https://pypi.tuna.tsinghua.edu.cn/simple"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Root "webapp\.venv"
$Python = Join-Path $Venv "Scripts\python.exe"

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

if (-not (Test-Path $Python)) {
    throw "未找到 webapp\.venv。请先运行仓库根目录的「一键部署环境.bat」。"
}

Write-Step "升级 pip"
& $Python -m pip install -q -U pip --index-url $Mirror

Write-Step "安装 Python 基础 + 统计 + 绘图栈"
$base = @(
    "numpy>=1.24,<3", "pandas>=2.0,<3", "scipy>=1.10,<2",
    "networkx>=3.0,<4", "openpyxl>=3.1,<4", "python-docx>=1.1", "jinja2>=3.1",
    "statsmodels>=0.14,<1", "lifelines>=0.27,<1", "scikit-learn>=1.3,<2", "patsy>=0.5",
    "matplotlib>=3.7,<4", "seaborn>=0.12,<1", "plotly>=5.15", "kaleido>=0.2"
)
& $Python -m pip install -q --index-url $Mirror $base

if ($Full) {
    Write-Step "加装机器学习库（-Full）"
    & $Python -m pip install -q --index-url $Mirror "xgboost>=2.0" "lightgbm>=4.0" "shap>=0.45"
}

Write-Step "安装 kunairuntime 到本地环境"
$rtPkg = Join-Path $Root "packages\kunairuntime"
& $Python -m pip install -q -e $rtPkg --index-url $Mirror

Write-Step "R 引擎探测"
$rscript = Get-Command Rscript -ErrorAction SilentlyContinue
if ($rscript) {
    Write-Host "  已找到 Rscript：$($rscript.Source)" -ForegroundColor Green
    Write-Host "  补装 R 包：Rscript -e `"install.packages(readLines('env/r_install.R'))`"" -ForegroundColor Yellow
} else {
    Write-Host "  未找到 Rscript。下载地址：https://cran.r-project.org/bin/windows/base/" -ForegroundColor Yellow
    Write-Host "  装完把 bin 目录加入 PATH，或设环境变量 KUNAI_RSCRIPT 指向 Rscript.exe" -ForegroundColor Yellow
}

Write-Step "LaTeX 引擎探测"
$tex = Get-Command xelatex -ErrorAction SilentlyContinue
if ($tex) {
    Write-Host "  已找到 xelatex：$($tex.Source)" -ForegroundColor Green
} else {
    Write-Host "  未找到 xelatex。中文论文建议装 TeX Live 2024 选 scheme-chinese：" -ForegroundColor Yellow
    Write-Host "  https://tug.org/texlive/acquire-netinstall.html" -ForegroundColor Yellow
}

Write-Step "运行时体检"
& $Python -m kunairuntime.cli doctor

Write-Host "`n完成。三引擎缺项按上面提示补装即可。" -ForegroundColor Green
