#Requires -Version 5.1
<#
.SYNOPSIS
  kunai 一键部署：找 Python → 建独立虚拟环境 → 装依赖 → 自检 → 写就绪标记。

.DESCRIPTION
  由「一键部署环境.bat」调用，也可以直接右键「使用 PowerShell 运行」。
  只操作本目录下的 webapp\.venv，不碰系统 Python、不改注册表、不装服务。
  重复运行是安全的：已建好的环境会复用，已装的包不会重装。

.PARAMETER Full
  额外安装深度学习 / 大模型 / 分子对接依赖（torch 体积大，默认不装）。

.PARAMETER Offline
  只从 offline-assets\wheels 装，不联网。

.PARAMETER Python
  指定用来建 venv 的解释器（也可用环境变量 KUNAI_PYTHON）。不给则自动查找。

.PARAMETER VenvDir
  venv 位置（也可用环境变量 KUNAI_VENV_DIR）。默认 webapp\.venv。
  仓库在同步盘里时建议放到同步盘外，例如 D:\kunai\_nosync\venv，
  否则约 1 GB、数万个文件会被网盘同步。

.PARAMETER IndexUrl
  pip 镜像（也可用环境变量 KUNAI_PIP_INDEX）。默认腾讯源；
  启动时先探测 5 秒，不通就直接用官方 PyPI，不再每一步都等超时。

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File env\setup_env.ps1
  powershell -ExecutionPolicy Bypass -File env\setup_env.ps1 -Full
  powershell -ExecutionPolicy Bypass -File env\setup_env.ps1 -VenvDir D:\kunai\_nosync\venv
#>
[CmdletBinding()]
param(
    [switch]$Full,
    [switch]$Offline,
    [string]$Python = $env:KUNAI_PYTHON,
    [string]$VenvDir = $env:KUNAI_VENV_DIR,
    [string]$IndexUrl = $env:KUNAI_PIP_INDEX
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$Root = Split-Path -Parent $PSScriptRoot          # 项目根
$AppDir = Join-Path $Root 'webapp'
if (-not $VenvDir) { $VenvDir = Join-Path $AppDir '.venv' }
$VenvDir = [System.IO.Path]::GetFullPath($VenvDir)
$VenvPy = Join-Path $VenvDir 'Scripts\python.exe'
$LogDir = Join-Path $PSScriptRoot 'logs'
$WheelDir = Join-Path $Root 'offline-assets\wheels'
# 默认腾讯源：2026-12-12 本机实测 34 MB/s；清华超时，阿里云/中科大 403，官方源约 140 kB/s
if (-not $IndexUrl) { $IndexUrl = 'https://mirrors.cloud.tencent.com/pypi/simple' }
$StateFile = Join-Path $AppDir 'var\env_ready.json'
$MinPython = [version]'3.11'

if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir -Force | Out-Null }
$LogFile = Join-Path $LogDir ("setup-{0}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))

function Log([string]$Message, [string]$Level = 'INFO') {
    $line = '[{0}] [{1}] {2}' -f (Get-Date -Format 'HH:mm:ss'), $Level, $Message
    Write-Host $line
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
}

function Fail([string]$Message) {
    Log $Message 'ERROR'
    Log "日志：$LogFile" 'ERROR'
    exit 1
}

Write-Host ''
Log '================ kunai 一键部署 ================'
Log "项目目录：$Root"
Log "虚拟环境：$VenvDir"
if ($Full) { Log '安装范围：全量（含 torch / transformers / rdkit）' }
else { Log '安装范围：标准（统计 + 机器学习 + 影像组学）' }

if (-not (Test-Path $AppDir)) { Fail "找不到 webapp 目录：$AppDir。请确认解压完整。" }

# ---------------------------------------------------------------------------
# 1. 找 Python
# ---------------------------------------------------------------------------
function Test-UsablePython([string]$Path) {
    # 关键：**文件存在 ≠ 能用**。虚拟环境被搬过盘、换过用户名之后，
    # Scripts\python.exe 还在，但它指向的解释器已经不存在，一执行就报
    # "did not find executable at ..."。旧版只做 Test-Path，于是永远选中
    # 那个死掉的 .venv_pnp，脚本卡在「无法执行 Python」，看起来像网络问题。
    if (-not $Path -or -not (Test-Path $Path)) { return $false }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'      # 探测失败不中断，交给调用方跳过
    try {
        $out = & $Path -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if (-not $out) { return $false }
        return ([version]("$out".Trim()) -ge $MinPython)
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $prev
    }
}

$Candidates = @()

# 0) 显式指定的解释器最优先
if ($Python) { $Candidates += $Python }

# 1) 启动器：它指向的是真正的系统解释器，不是某个 venv 的副本
$pyLauncher = Get-Command py -ErrorAction SilentlyContinue
if ($pyLauncher) {
    try {
        $probe = & py -3 -c "import sys; print(sys.executable)" 2>$null
        if ($probe) { $Candidates += $probe.Trim() }
    } catch { }
}

# 2) PATH 里的 python
$cmd = Get-Command python -ErrorAction SilentlyContinue
if ($cmd) { $Candidates += $cmd.Source }

# 3) 复用的外部环境（注意：**不含 webapp\.venv**，那个是本脚本要重建的对象）
$Candidates += (Join-Path $Root '.venv_pnp\Scripts\python.exe')
$Candidates += (Join-Path $Root '.venv\Scripts\python.exe')

# 4) 没勾 PATH 也能救：扫常见安装位置（含 WorkBuddy 自带的 3.13）
$Bases = @(
    (Join-Path $env:LOCALAPPDATA 'Programs\Python'),
    (Join-Path $env:USERPROFILE 'AppData\Local\Programs\Python'),
    'C:\Python313', 'C:\Python312', 'C:\Python311',
    (Join-Path $env:USERPROFILE 'anaconda3'),
    (Join-Path $env:USERPROFILE 'miniconda3'),
    'C:\ProgramData\anaconda3',
    (Join-Path $env:USERPROFILE '.workbuddy\binaries\python\versions')
)
foreach ($b in $Bases) {
    if (-not (Test-Path $b)) { continue }
    # 直接看 <base>\python.exe 与 <base>\<子目录>\python.exe。
    # 不能只靠 -Recurse：PowerShell 5.1 递归时不进入联接点（junction），
    # WorkBuddy 的 versions\3.13.12 就是联接点，旧写法会漏掉它。
    $Candidates += (Join-Path $b 'python.exe')
    Get-ChildItem $b -Directory -Force -ErrorAction SilentlyContinue |
        ForEach-Object { $Candidates += (Join-Path $_.FullName 'python.exe') }
    Get-ChildItem $b -Filter 'python.exe' -Recurse -Depth 3 -ErrorAction SilentlyContinue |
        ForEach-Object { $Candidates += $_.FullName }
}
$Candidates = @($Candidates | Where-Object { $_ } | Select-Object -Unique)

$SystemPy = $null
foreach ($p in $Candidates) {
    if (Test-UsablePython $p) { $SystemPy = $p; break }
    elseif (Test-Path $p) { Log "跳过不可用的解释器：$p" 'WARN' }
}

if (-not $SystemPy) {
    Log "没有找到 Python。请先安装 Python $MinPython 或更高版本（推荐 3.13）：" 'ERROR'
    Log '  https://www.python.org/downloads/windows/' 'ERROR'
    Log '安装时务必勾选 “Add python.exe to PATH”，装完重新双击本脚本。' 'ERROR'
    Start-Process 'https://www.python.org/downloads/windows/'
    exit 2
}

$VersionText = & $SystemPy -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
if (-not $VersionText) { Fail "无法执行 Python：$SystemPy" }
$Version = [version]$VersionText.Trim()
Log "找到 Python $Version ：$SystemPy"
if ($Version -lt $MinPython) {
    Fail "Python 版本过低（$Version），需要 $MinPython 及以上。请升级后重试。"
}
if ($Version -ne [version]'3.13') { Log "Python $Version 可用，但推荐 3.13（与锁文件一致）" 'WARN' }

# ---------------------------------------------------------------------------
# 2. 建虚拟环境
# ---------------------------------------------------------------------------
if (Test-UsablePython $VenvPy) {
    Log '复用已有虚拟环境'
} else {
    if (Test-Path $VenvDir) {
        # 半坏的环境比没有更麻烦：pip 能跑、python 不能跑。
        # 与其在它上面修补，不如重建——依赖都在网/离线 wheel 里，重装是可预期的。
        Log '已有虚拟环境不可用（解释器已失效），删除后重建' 'WARN'
        Remove-Item $VenvDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    Log '创建虚拟环境（约 10 秒）…'
    & $SystemPy -m venv $VenvDir
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPy)) {
        Fail '创建虚拟环境失败。多为 Python 安装不完整（缺 venv 模块），建议重装 Python 并勾选全部组件。'
    }
}

# 先花 5 秒探测镜像：不通就整轮改用官方源，免得每个 pip 命令都卡到超时
$PypiUrl = 'https://pypi.org/simple'
if (-not $Offline) {
    try {
        $probe = Invoke-WebRequest -Uri ($IndexUrl.TrimEnd('/') + '/pip/') -UseBasicParsing -TimeoutSec 5
        if ($probe.StatusCode -ne 200) { throw "HTTP $($probe.StatusCode)" }
        Log "pip 源：$IndexUrl"
    } catch {
        Log "镜像 $IndexUrl 不可达（$($_.Exception.Message)），本轮改用官方 PyPI" 'WARN'
        $IndexUrl = $PypiUrl
    }
}

& $VenvPy -m pip install --upgrade pip --disable-pip-version-check -q -i $IndexUrl
if ($LASTEXITCODE -ne 0 -and $IndexUrl -ne $PypiUrl) {
    Log '镜像源升级 pip 失败，改用官方源' 'WARN'
    $IndexUrl = $PypiUrl
    & $VenvPy -m pip install --upgrade pip --disable-pip-version-check -q -i $IndexUrl
}

# ---------------------------------------------------------------------------
# 3. 装依赖
# ---------------------------------------------------------------------------
# chemistry（rdkit）不是可选项：webapp\app\api\tools.py 在顶层 import rdkit，
# 缺了它 import app.main 直接失败，服务起不来。
$Extras = 'stat,ml,imaging,chemistry'
if ($Full) { $Extras = 'stat,ml,imaging,chemistry,dl,llm' }

if ($Offline -or (Test-Path $WheelDir)) {
    if (-not (Test-Path $WheelDir)) {
        Fail "离线模式需要 $WheelDir 目录，但它不存在。"
    }
    Log "从本地 wheel 安装：$WheelDir"
    $Base = @('fastapi', 'uvicorn', 'pyyaml', 'python-multipart', 'pandas', 'numpy',
              'openpyxl', 'XlsxWriter', 'python-docx', 'scipy', 'statsmodels',
              'lifelines', 'matplotlib', 'seaborn', 'scikit-learn')
    & $VenvPy -m pip install --no-index --find-links $WheelDir --disable-pip-version-check @Base
    if ($LASTEXITCODE -ne 0) { Fail '离线安装失败：wheel 目录里缺少部分包。' }
} else {
    Log "安装依赖组：$Extras（首次可能 5–15 分钟）"
    Push-Location $Root
    try {
        & $VenvPy -m pip install -e "webapp[$Extras]" --disable-pip-version-check -i $IndexUrl
        if ($LASTEXITCODE -ne 0 -and $IndexUrl -ne $PypiUrl) {
            Log '镜像源失败，改用官方 PyPI 重试' 'WARN'
            & $VenvPy -m pip install -e "webapp[$Extras]" --disable-pip-version-check
        }
        if ($LASTEXITCODE -ne 0) { Fail '依赖安装失败。请检查网络后重跑本脚本（已装好的不会重装）。' }
    } finally {
        Pop-Location
    }
}

# ---------------------------------------------------------------------------
# 4. 自检
# ---------------------------------------------------------------------------
Log '自检：导入核心依赖…'
& $VenvPy -c "import fastapi, uvicorn, pandas, numpy, scipy; print('core ok')"
if ($LASTEXITCODE -ne 0) { Fail '依赖导入失败，安装可能不完整。请重跑本脚本。' }

Log '自检：加载后端应用…'
Push-Location $AppDir
try {
    & $VenvPy -c "import app.main; print('app ok')"
    if ($LASTEXITCODE -ne 0) { Fail '后端加载失败。上面一行是具体错误，请连同日志一起反馈。' }
} finally {
    Pop-Location
}

# ---------------------------------------------------------------------------
# 5. 写就绪标记
# ---------------------------------------------------------------------------
$StateDir = Split-Path -Parent $StateFile
if (-not (Test-Path $StateDir)) { New-Item -ItemType Directory -Path $StateDir -Force | Out-Null }
$Pkgs = & $VenvPy -c "import fastapi, pandas, numpy; print('fastapi ' + fastapi.__version__ + ' / pandas ' + pandas.__version__ + ' / numpy ' + numpy.__version__)"
$State = [ordered]@{
    python = $VenvPy
    venv_dir = $VenvDir
    base_python = $SystemPy
    index_url = $IndexUrl
    python_version = $VersionText.Trim()
    extras = $Extras
    offline = [bool]$Offline
    packages = "$Pkgs"
    ready_at = (Get-Date -Format 's')
}
$State | ConvertTo-Json -Depth 4 | Set-Content -Path $StateFile -Encoding UTF8

Write-Host ''
Log '=============================================='
Log '部署完成。'
Log "  解释器：$VenvPy"
Log "  依赖：$Pkgs"
Log "  就绪标记：$StateFile"
Log ''
Log '下一步：双击「更新并启动系统.bat」'
Log "日志：$LogFile"
exit 0
