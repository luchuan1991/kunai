# Windows x64 client for the shared Kunai service.
[CmdletBinding()]
param(
    [string]$PythonExe = "python",
    [string]$WebViewPackage = "",
    [string]$OutputDirectory = ""
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$version = & $PythonExe (Join-Path $root 'release\common\version.py')
if ($LASTEXITCODE -ne 0 -or !$version) { throw 'Cannot read Kunai version.' }
& $PythonExe (Join-Path $root 'release\common\assets_manifest.py')
if ($LASTEXITCODE -ne 0) { throw 'Release manifest check failed.' }

if (!$OutputDirectory) { $OutputDirectory = Join-Path $root "release\dist\$version" }
[IO.Directory]::CreateDirectory($OutputDirectory) | Out-Null
$destination = Join-Path $OutputDirectory "kunai-$version-win-x64.zip"
$buildDir = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ("kunai-studio-" + [guid]::NewGuid()))
$stage = New-Item -ItemType Directory -Path (Join-Path $buildDir 'Kunai')
$sdkVersion = '1.0.2903.40'
if (!$WebViewPackage) {
    $WebViewPackage = Join-Path $buildDir 'WebView2.zip'
    $source = "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$sdkVersion/microsoft.web.webview2.$sdkVersion.nupkg"
    Invoke-WebRequest -Uri $source -OutFile $WebViewPackage -UseBasicParsing
}
$digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $WebViewPackage).Hash
if ($digest -ne 'EF128016DD1E51C59178C827ED5B8AA3322C57AFA8675D930F8109505542AD74') {
    throw 'Microsoft.Web.WebView2 SDK checksum mismatch.'
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [IO.Compression.ZipFile]::OpenRead((Resolve-Path $WebViewPackage).Path)
try {
    $assets = @('lib/net462/Microsoft.Web.WebView2.Core.dll',
                'lib/net462/Microsoft.Web.WebView2.WinForms.dll',
                'runtimes/win-x64/native/WebView2Loader.dll', 'LICENSE.txt', 'NOTICE.txt')
    foreach ($asset in $assets) {
        $entry = $archive.GetEntry($asset)
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, (Join-Path $stage $entry.Name))
    }
} finally {
    $archive.Dispose()
}

$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $csc /nologo /codepage:65001 /target:winexe /platform:x64 /optimize+ `
    "/out:$stage\Kunai.exe" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll `
    "/reference:$stage\Microsoft.Web.WebView2.Core.dll" "/reference:$stage\Microsoft.Web.WebView2.WinForms.dll" `
    (Join-Path $PSScriptRoot 'Studio.cs')
if ($LASTEXITCODE -ne 0) { throw 'Kunai Windows client compilation failed.' }

& $PythonExe (Join-Path $root 'packages\medprotect\build.py') audit $stage.FullName
if ($LASTEXITCODE -ne 0) { throw 'Release audit failed.' }
$package = Join-Path $buildDir 'studio.zip'
[IO.Compression.ZipFile]::CreateFromDirectory($stage.FullName, $package, [IO.Compression.CompressionLevel]::Optimal, $true)
Copy-Item -LiteralPath $package -Destination $destination
Get-FileHash -Algorithm SHA256 -LiteralPath $destination | Format-List

# Installer: embed the portable zip into setup.exe compiled from Installer.cs.
# Keep this file ASCII-only: Windows PowerShell 5.1 reads BOM-less scripts as ANSI,
# and non-ASCII comments can swallow the following line.
$versionFile = [IO.Path]::Combine($buildDir.FullName, 'version.txt')
[IO.File]::WriteAllText($versionFile, $version, [Text.UTF8Encoding]::new($false))
$setup = Join-Path $OutputDirectory "kunai-$version-win-x64-setup.exe"
& $csc /nologo /codepage:65001 /target:winexe /platform:x64 /optimize+ `
    "/out:$setup" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll `
    "/reference:System.IO.Compression.dll" "/reference:System.IO.Compression.FileSystem.dll" `
    "/resource:$package,payload.zip" "/resource:$versionFile,version.txt" `
    (Join-Path $PSScriptRoot 'Installer.cs')
if ($LASTEXITCODE -ne 0) { throw 'Kunai Windows installer compilation failed.' }
Get-FileHash -Algorithm SHA256 -LiteralPath $setup | Format-List
