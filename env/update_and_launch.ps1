#Requires -Version 5.1
<#
.SYNOPSIS
  kunai 启动器：校验环境 → 检查更新 → 找空闲端口 → 起服务 → 开浏览器。

.DESCRIPTION
  由「更新并启动系统.bat」调用。服务在前台窗口运行，关掉窗口即停止。
  重复双击是安全的：已在运行时不会再起一个，只把浏览器指过去。

.PARAMETER Port
  起始端口，默认 8000；被占用时自动往后找。

.PARAMETER NoBrowser
  只起服务，不开浏览器（远程桌面 / 服务器上用）。

.PARAMETER Reload
  代码改动自动重载（开发用）。

.PARAMETER NoUpdate
  跳过依赖检查，直接启动（赶时间时用）。

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File env\update_and_launch.ps1
  powershell -ExecutionPolicy Bypass -File env\update_and_launch.ps1 -Port 8010 -NoBrowser
#>
[CmdletBinding()]
param(
    [int]$Port = 8000,
    [switch]$NoBrowser,
    [switch]$Reload,
    [switch]$NoUpdate
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

<#
Windows 的环境变量名不区分大小写，但 .NET 的字典区分。机器上同时存在
HTTPS_PROXY 与 https_proxy（常见于装过多个代理工具的电脑）时，
Start-Process 会在内部建环境块时报 ArgumentException：
「已添加了具有相同键的项」。这里先按小写去重、删掉后出现的那个，
只影响本进程，不改系统设置。
#>
function Repair-DuplicateEnv {
    try {
        $all = [System.Environment]::GetEnvironmentVariables()
        $seen = New-Object 'System.Collections.Generic.HashSet[string]'
        foreach ($k in @($all.Keys)) {
            $lower = ([string]$k).ToLowerInvariant()
            if (-not $seen.Add($lower)) {
                [System.Environment]::SetEnvironmentVariable([string]$k, $null)
            }
        }
    } catch { }
}
Repair-DuplicateEnv

$Root = Split-Path -Parent $PSScriptRoot
$AppDir = Join-Path $Root 'webapp'
$VenvPy = Join-Path $AppDir '.venv\Scripts\python.exe'
$StateFile = Join-Path $AppDir 'var\env_ready.json'
$LogDir = Join-Path $PSScriptRoot 'logs'
$IndexUrl = if ($env:KUNAI_PIP_INDEX) { $env:KUNAI_PIP_INDEX } else { 'https://mirrors.cloud.tencent.com/pypi/simple' }

if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir -Force | Out-Null }
$LogFile = Join-Path $LogDir ("launch-{0}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))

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
Log '================ kunai 启动 ================'

# ---------------------------------------------------------------------------
# 1. 找解释器
# ---------------------------------------------------------------------------
# 就绪标记优先：setup_env.ps1 可能把 venv 建在同步盘外（-VenvDir / KUNAI_VENV_DIR），
# 只看 webapp\.venv 会找不到。标记缺失或失效时才回退到默认位置。
$Py = $null
if (Test-Path $StateFile) {
    try {
        $state = Get-Content -Raw -Encoding UTF8 $StateFile | ConvertFrom-Json
        if ($state.python -and (Test-Path $state.python)) { $Py = $state.python }
        if ($state.index_url) { $IndexUrl = $state.index_url }
    } catch { }
}
if (-not $Py -and (Test-Path $VenvPy)) { $Py = $VenvPy }

if (-not $Py) {
    Log '还没有可用的运行环境。' 'ERROR'
    Log '请先双击「一键部署环境.bat」，装好后再回来启动。' 'ERROR'
    exit 2
}

# ---------------------------------------------------------------------------
# 2. 依赖是否需要更新
# ---------------------------------------------------------------------------
if (-not $NoUpdate -and (Test-Path $StateFile)) {
    $PyProj = Join-Path $AppDir 'pyproject.toml'
    if (Test-Path $PyProj) {
        try {
            $state = Get-Content -Raw -Encoding UTF8 $StateFile | ConvertFrom-Json
            $readyAt = [datetime]::Parse($state.ready_at)
            $changed = (Get-Item $PyProj).LastWriteTime -gt $readyAt
            if ($changed) {
                Log '检测到依赖清单有变动，补装依赖（约 1–3 分钟）…' 'WARN'
                Push-Location $Root
                try {
                    & $Py -m pip install -e 'webapp[stat,ml,imaging,chemistry]' --disable-pip-version-check -q -i $IndexUrl
                    if ($LASTEXITCODE -ne 0) {
                        & $Py -m pip install -e 'webapp[stat,ml,imaging,chemistry]' --disable-pip-version-check -q
                    }
                } finally {
                    Pop-Location
                }
                $state.ready_at = (Get-Date -Format 's')
                $state | ConvertTo-Json -Depth 4 | Set-Content -Path $StateFile -Encoding UTF8
                Log '依赖已更新'
            }
        } catch {
            Log '依赖检查跳过（就绪标记读取失败）' 'WARN'
        }
    }
}

# ---------------------------------------------------------------------------
# 3. 已经在跑就直接开浏览器
# ---------------------------------------------------------------------------
function Test-Endpoint([int]$P) {
    try {
        # /api/health 在 security.PUBLIC 白名单里，strict 档位下也不要求登录；
        # 原来探的 /api/caps/env 在 strict 下会 401，启动器就误判「没起来」。
        $r = Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/api/health" -f $P) `
            -UseBasicParsing -TimeoutSec 2
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

function Test-PortBusy([int]$P) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $client.Connect('127.0.0.1', $P)
        return $true
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

for ($p = $Port; $p -lt ($Port + 20); $p++) {
    # 先看端口有没有人监听：没有就跳过，别让 Invoke-WebRequest 白等 2 秒。
    # 这一步不做的话，20 个空端口会把启动硬拖慢 40 秒。
    if (-not (Test-PortBusy $p)) { continue }
    if (Test-Endpoint $p) {
        $url = "http://127.0.0.1:$p/"
        Log "kunai 已经在运行：$url"
        if (-not $NoBrowser) { Start-Process $url }
        Log '无需重复启动。若要重启，先关掉原来那个服务窗口。'
        Write-Host ''
        Log '按任意键关闭本窗口（不影响已在运行的服务）'
        try { $null = $Host.UI.RawUI.ReadKey('NoEcho,IncludeKeyDown') } catch { }
        exit 0
    }
}

# ---------------------------------------------------------------------------
# 4. 挑端口
# ---------------------------------------------------------------------------
$Chosen = $Port
for ($p = $Port; $p -lt ($Port + 20); $p++) {
    if (-not (Test-PortBusy $p)) { $Chosen = $p; break }
}
$Url = "http://127.0.0.1:$Chosen/"
if ($Chosen -ne $Port) { Log "端口 $Port 被占用，改用 $Chosen" 'WARN' }

# ---------------------------------------------------------------------------
# 5. 起服务
# ---------------------------------------------------------------------------
$RunArgs = @('run.py', '--port', "$Chosen", '--host', '127.0.0.1')
if ($Reload) { $RunArgs += '--reload' }

Log "启动服务：$Url"
Log '（这个窗口就是服务窗口，关掉它就停了；最小化即可继续用）'
Write-Host ''

try {
    $proc = Start-Process -FilePath $Py -ArgumentList $RunArgs -WorkingDirectory $AppDir `
        -NoNewWindow -PassThru
} catch {
    # 兜底：绕开 Start-Process 的环境块构建，直接用 .NET 起进程
    Log "常规启动方式失败（$($_.Exception.Message)），改用直连方式" 'WARN'
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Py
    $psi.Arguments = ($RunArgs -join ' ')
    $psi.WorkingDirectory = $AppDir
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $false
    try {
        $proc = [System.Diagnostics.Process]::Start($psi)
    } catch {
        Fail "无法启动服务：$($_.Exception.Message)"
    }
}

$ready = $false
for ($i = 0; $i -lt 60; $i++) {
    if ($proc.HasExited) { break }
    if (Test-Endpoint $Chosen) { $ready = $true; break }
    Start-Sleep -Milliseconds 800
}

if (-not $ready) {
    if ($proc.HasExited) {
        Fail "服务启动失败（退出码 $($proc.ExitCode)）。上面窗口里的报错是原因；完整日志在 $LogFile"
    }
    Log '服务已启动但健康检查超时，可能是首次加载依赖较慢' 'WARN'
}

if (-not $NoBrowser) {
    Start-Process $Url
    Log "浏览器已打开：$Url"
} else {
    Log "服务已就绪（未开浏览器）：$Url"
}

Log '------------------------------------------------'
Log '关闭本窗口即停止服务。'
Write-Host ''

# 前台等待，让日志继续刷在窗口里
while (-not $proc.HasExited) { Start-Sleep -Seconds 2 }
Log "服务已退出（退出码 $($proc.ExitCode)）"
exit $proc.ExitCode
