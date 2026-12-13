#Requires -Version 5.1
<#
.SYNOPSIS
  kunai 质量门禁：一条命令回答「现在是不是好的」。

.DESCRIPTION
  依次跑 5 道检查，任何一道失败即整体失败（退出码 1）：
    1. ruff 正确性规则（未定义名、语法、重复定义；按 py311 目标检查）
    2. tools/check_paths.py   路径不变量（裸盘符路径 = ERROR）
    3. tools/check_links.py   文档相对链接
       tools/data_manifest.py --check   代码在用的数据文件必须存在
       tools/check_versions.py          pyproject 与 __init__ 的版本号一致
    4. pytest kunai_std/tests 标准库单测（约 10 秒）
    5. pytest webapp/tests    平台测试（约 10 分钟，-Quick 时跳过）

  风格类规则（import 排序、注解写法等）不在门禁里：存量约 700 条，
  先止住「会在运行时炸」的那一类，风格问题按目录逐步清。

  不是 scripts/check.sh：那个是 NPU 机器的医生体检，同名会混淆。

.PARAMETER Quick
  跳过 webapp 全量测试，只跑静态检查 + kunai_std 单测（提交前用）。

.PARAMETER Python
  解释器；默认读 webapp\var\env_ready.json（env\setup_env.ps1 写入）。

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\gate.ps1 -Quick
  powershell -ExecutionPolicy Bypass -File scripts\gate.ps1
#>
[CmdletBinding()]
param(
    [switch]$Quick,
    [string]$Python = $env:KUNAI_PYTHON
)

$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$env:PYTHONIOENCODING = 'utf-8'

if (-not $Python) {
    $state = Join-Path $Root 'webapp\var\env_ready.json'
    if (Test-Path $state) {
        try { $Python = (Get-Content -Raw -Encoding UTF8 $state | ConvertFrom-Json).python } catch { }
    }
}
if (-not $Python -or -not (Test-Path $Python)) {
    Write-Host '[FAIL] 找不到解释器。先运行 env\setup_env.ps1，或用 -Python 指定。' -ForegroundColor Red
    exit 1
}

$results = @()
function Invoke-Step([string]$Name, [scriptblock]$Body) {
    Write-Host ''
    Write-Host "==> $Name" -ForegroundColor Cyan
    $t = Get-Date
    & $Body
    $code = $LASTEXITCODE
    $sec = [int]((Get-Date) - $t).TotalSeconds
    $script:results += [pscustomobject]@{ Step = $Name; Ok = ($code -eq 0); Sec = $sec }
}

$ruffTargets = @('webapp\app', 'kunai_std', 'tools', 'doctor.py', 'kunai_paths.py', 'kunai_runtime.py')

Invoke-Step 'ruff 正确性' {
    & $Python -m ruff check @ruffTargets --select 'F63,F7,F82,F811' --target-version py311 --output-format concise
}
Invoke-Step '路径不变量' { & $Python tools\check_paths.py }
Invoke-Step '文档链接' { & $Python tools\check_links.py }
Invoke-Step '数据清单' { & $Python tools\data_manifest.py --check }
Invoke-Step '版本一致' { & $Python tools\check_versions.py }
Invoke-Step 'kunai_std 单测' { & $Python -m pytest kunai_std\tests -q -p no:cacheprovider }
if (-not $Quick) {
    Invoke-Step 'webapp 测试' { Push-Location webapp; & $Python -m pytest tests -q -p no:cacheprovider; $c = $LASTEXITCODE; Pop-Location; $global:LASTEXITCODE = $c }
}

Write-Host ''
Write-Host '================ 门禁结果 ================'
foreach ($r in $results) {
    $tag = if ($r.Ok) { '[OK]  ' } else { '[FAIL]' }
    $color = if ($r.Ok) { 'Green' } else { 'Red' }
    Write-Host ("{0} {1,-16} {2,4}s" -f $tag, $r.Step, $r.Sec) -ForegroundColor $color
}
$failed = @($results | Where-Object { -not $_.Ok }).Count
if ($failed) { Write-Host "$failed 道未通过" -ForegroundColor Red; exit 1 }
Write-Host '全部通过' -ForegroundColor Green
exit 0
