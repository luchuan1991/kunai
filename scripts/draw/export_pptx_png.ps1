# 把 PPTX 逐页导出为 PNG（用本机 PowerPoint COM）
#
# 为什么不走 LibreOffice：本机没装，而 PowerPoint 已经在，直接用它最稳。
# 导出尺寸固定 1920×1080，够切图；再大只会拖慢 COM 往返。
#
# 用法：powershell -File scripts/draw/export_pptx_png.ps1 -Src <pptx> -Out <dir>

param(
  [Parameter(Mandatory = $true)][string]$Src,
  [Parameter(Mandatory = $true)][string]$Out,
  [int]$Width = 1920,
  [int]$Height = 1080
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path $Out)) { New-Item -ItemType Directory -Path $Out -Force | Out-Null }
$Src = (Resolve-Path $Src).Path
$Out = (Resolve-Path $Out).Path

$app = $null
$pres = $null
try {
  $app = New-Object -ComObject PowerPoint.Application
  # WithWindow 必须为 True：2007/2010 在无窗口模式下 Export 会抛 0x80004005
  $pres = $app.Presentations.Open($Src, $true, $false, $true)
  $n = $pres.Slides.Count
  Write-Output "slides=$n"
  for ($i = 1; $i -le $n; $i++) {
    $file = Join-Path $Out ("p{0:d3}.png" -f $i)
    $pres.Slides.Item($i).Export($file, "PNG", $Width, $Height)
    if ($i % 20 -eq 0) { Write-Output "exported $i / $n" }
  }
  Write-Output "done $n"
}
finally {
  if ($pres) { try { $pres.Close() } catch {} }
  if ($app) { try { $app.Quit() } catch {} }
  [System.Runtime.Interopservices.Marshal]::ReleaseComObject($app) | Out-Null
  [GC]::Collect()
}
