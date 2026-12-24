<#
.SYNOPSIS
    把阿里云 kunai 的最新备份拉到本机并校验（定期跑，防服务器被攻击后无法恢复）。

.DESCRIPTION
    依赖 WorkBuddy 的 Workbench CLI（本机已装，路径见 $Wb）。
    流程：列服务器最新备份 → 下载 tar.gz 与 .sha256 → 校验哈希 → 保留最近 N 份。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\pull_backup.ps1
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\pull_backup.ps1 -InstallTask   # 装成每天 04:00 的计划任务
#>
param(
    [string]$InstanceId = 'i-7xvdrn7pfetw5teniqns',
    [string]$Region = 'cn-guangzhou',
    [string]$Dest = 'D:\kunai\_backup',
    [int]$Keep = 7,
    [switch]$InstallTask
)

$ErrorActionPreference = 'Continue'   # workbench 进度条走 stderr，Stop 会把它当错误中断脚本
$Wb = Join-Path $env:LOCALAPPDATA 'Programs\workbench\workbench.exe'
if (-not (Test-Path $Wb)) { throw "找不到 workbench.exe：$Wb" }

if ($InstallTask) {
    $self = $MyInvocation.MyCommand.Path
    $cmd = "powershell -ExecutionPolicy Bypass -File `"$self`""
    schtasks /Create /F /SC DAILY /TN 'kunai-pull-backup' /TR $cmd /ST 04:00 | Out-Null
    Write-Host "已创建计划任务 kunai-pull-backup（每天 04:00）。删除：schtasks /Delete /TN kunai-pull-backup /F"
    exit 0
}

New-Item -ItemType Directory -Path $Dest -Force | Out-Null

$raw = & $Wb exec -i $InstanceId --region $Region --timeout 90 `
    --command 'ls -1t /data/kunai/backup/kunai-*.tar.gz 2>/dev/null | head -1' 2>$null | Out-String
$latest = ($raw -split "`r?`n" | Where-Object { $_ -match 'kunai-.*\.tar\.gz$' } | Select-Object -First 1)
if (-not $latest) {
    Write-Host "服务器上没有备份。先在服务器跑：sudo bash /opt/kunai/deploy/backup_kunai.sh"
    exit 1
}
$latest = $latest.Trim()
$name = Split-Path $latest -Leaf
$target = Join-Path $Dest $name

if (Test-Path $target) {
    Write-Host "本地已有最新备份：$name"
} else {
    Write-Host "下载 $name ..."
    function Invoke-WbDownload([string]$Remote, [string]$Local) {
        for ($i = 1; $i -le 3; $i++) {
            & $Wb download $Remote $Local --instance-id $InstanceId --region $Region -f 2>$null | Out-Null
            if ((Test-Path $Local) -and ((Get-Item $Local).Length -gt 0)) { return }
            Write-Host "  第 $i 次下载失败，重试 ..."
            Start-Sleep -Seconds 8
        }
        throw "下载失败：$Remote"
    }
    Invoke-WbDownload $latest $target
    # 哈希走 exec 直接读（文件小，避免再走一次对象存储下载）
    $hashRaw = & $Wb exec -i $InstanceId --region $Region --timeout 60 `
        --command "cat $latest.sha256" 2>$null | Out-String
    $expected = ($hashRaw -split '\s+' | Where-Object { $_ -match '^[0-9a-f]{64}$' } |
        Select-Object -First 1)
    if (-not $expected) { throw "取不到服务器端 sha256：$latest.sha256" }
    $expected = $expected.ToLower()
    $actual = (Get-FileHash $target -Algorithm SHA256).Hash.ToLower()
    if ($expected -ne $actual) {
        Remove-Item $target -Force -ErrorAction SilentlyContinue
        throw "sha256 不一致（期望 $expected，实得 $actual），已删除本地副本"
    }
    $mb = [math]::Round((Get-Item $target).Length / 1MB, 1)
    Write-Host "校验通过：$name（$mb MB）"
}

Get-ChildItem $Dest -Filter 'kunai-*.tar.gz' |
    Sort-Object LastWriteTime -Descending |
    Select-Object -Skip $Keep |
    ForEach-Object { Remove-Item $_.FullName -Force; Write-Host "清理旧备份 $($_.Name)" }

Write-Host "备份目录：$Dest"
