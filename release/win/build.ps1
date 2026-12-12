<#
.SYNOPSIS
    kunai · Windows 安装包构建脚本（骨架）

.DESCRIPTION
    五步：体检 → 编译算法层 → 编译服务入口 → 完整性清单 → 打壳。
    每一步失败即中断（$ErrorActionPreference = 'Stop'），不产生半成品。

    用法（在仓库根执行）：
        powershell -ExecutionPolicy Bypass -File release/win/build.ps1
        powershell -ExecutionPolicy Bypass -File release/win/build.ps1 -SkipShell

.NOTES
    未在真机端到端验证。首次跑之前先读 release/win/README.md 的前置条件。
    需要：Python 3.11 x64、VS Build Tools(C++)、Rust、Node 18+。
#>
[CmdletBinding()]
param(
    [switch]$SkipShell,              # 跳过 Tauri 打壳（壳工程未建时用）
    [string]$PythonExe = "py",
    [string]$OutDir = "build"
)

$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot "..\..")
$Root = Get-Location

Write-Host "== kunai win build @ $Root ==" -ForegroundColor Cyan

# ---- 0) 版本号（单一来源：webapp/pyproject.toml） ----
$Ver = & python release/common/version.py
Write-Host "version = $Ver"

# ---- 1) 分层体检：先确认哪些东西不该加密 ----
python release/common/assets_manifest.py
if ($LASTEXITCODE -ne 0) { throw "资源清单校验未通过：缺路径 / 红线目录失效 / 版本漂移" }
python -m medprotect.build plan
python -m medprotect.build audit $OutDir
if ($LASTEXITCODE -ne 0) { throw "体检未通过：产物里有残留源码，拒绝继续打包" }

# ---- 2) 编译算法层（T1 通用 + T2 核心） ----
python -m medprotect.build nuitka packages/medstat --module --out "$OutDir/protected"
python -m medprotect.build nuitka packages/medml   --module --out "$OutDir/protected"
python -m medprotect.build nuitka packages/meddl   --module --out "$OutDir/protected" --strip

# ---- 3) 编译服务入口（standalone，不做 onefile） ----
if (-not (Test-Path "$OutDir/server")) { New-Item -ItemType Directory -Path "$OutDir/server" | Out-Null }
python -m nuitka --standalone --assume-yes-for-downloads `
    --enable-plugin=anti-bloat `
    --include-package=app `
    --include-data-dir=webapp/static=static `
    --include-data-dir=webapp/content=content `
    --output-dir="$OutDir/server" `
    webapp/run.py
if ($LASTEXITCODE -ne 0) { throw "Nuitka 编译服务入口失败" }

# ---- 4) 完整性清单（发布密钥从环境变量读，不写进脚本） ----
if (-not $env:KUNAI_RELEASE_KEY) {
    Write-Warning "未设置 KUNAI_RELEASE_KEY，跳过完整性清单（正式发布不能跳过）"
} else {
    python -m medprotect.build integrity "$OutDir/protected" --key $env:KUNAI_RELEASE_KEY
}

# ---- 5) 打壳 ----
if ($SkipShell) {
    Write-Host "跳过 Tauri 打壳（-SkipShell）" -ForegroundColor Yellow
} else {
    Write-Host "Tauri 壳工程尚未创建，见 release/win/README.md 的「当前缺口」" -ForegroundColor Yellow
    # cargo tauri build --target x86_64-pc-windows-msvc
}

Write-Host "== 完成：产物在 $OutDir ==" -ForegroundColor Green
