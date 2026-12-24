<#
.SYNOPSIS
    把本机（桌面版）用户数据上行到阿里云 kunai：只增不覆盖，数据库以服务端为准。

.DESCRIPTION
    打包 webapp/var 下的 uploads / analysis / projects → 传到服务器 /data/kunai/incoming/
    → 服务器跑 deploy/ingest_incoming.sh 做「只新增、不覆盖」入库。
    账号、订单、额度等数据库记录不同步（以服务端为准），避免双向冲突。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\sync_up.ps1 -DryRun
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\sync_up.ps1
#>
param(
    [string]$InstanceId = 'i-7xvdrn7pfetw5teniqns',
    [string]$Region = 'cn-guangzhou',
    [string]$VarDir = 'D:\kunai\kunai\webapp\var',
    [string]$WorkDir = 'D:\kunai\_backup',
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$Wb = Join-Path $env:LOCALAPPDATA 'Programs\workbench\workbench.exe'
if (-not (Test-Path $Wb)) { throw "找不到 workbench.exe：$Wb" }

$dirs = @('uploads', 'analysis', 'projects') | Where-Object { Test-Path (Join-Path $VarDir $_) }
if (-not $dirs) { Write-Host "本机 $VarDir 下没有可同步的目录"; exit 1 }

New-Item -ItemType Directory -Path $WorkDir -Force | Out-Null
$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$pkg = Join-Path $WorkDir "up-$ts.tgz"
Write-Host "打包 $($dirs -join ', ') -> $pkg"
& tar -czf $pkg -C $VarDir @dirs
if ($LASTEXITCODE -ne 0) { throw "打包失败（需要 Windows 自带 tar）" }
Write-Host ("包大小 {0} MB" -f [math]::Round((Get-Item $pkg).Length / 1MB, 1))

& $Wb exec -i $InstanceId --region $Region --timeout 60 `
    --command 'mkdir -p /data/kunai/incoming/processed' | Out-Null
& $Wb upload $pkg "/data/kunai/incoming/up-$ts.tgz" --instance-id $InstanceId --region $Region -f | Out-Null

$flag = if ($DryRun) { '--dry-run' } else { '' }
Write-Host "服务器入库（$(if ($DryRun) { '演练' } else { '只增不覆盖' })) ..."
$out = & $Wb exec -i $InstanceId --region $Region --timeout 300 `
    --command "sudo bash /opt/kunai/deploy/ingest_incoming.sh $flag" 2>&1 | Out-String
Write-Host $out

if (-not $DryRun) { Remove-Item $pkg -Force }
Write-Host "完成。"
