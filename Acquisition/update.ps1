param([string]$Version, [string]$ReleaseRoot)
$ErrorActionPreference = 'Stop'
$repository = 'yankunm/PhotonLab-Acquisition'
if (-not $Version) {
    $releases = Invoke-RestMethod -Uri "https://api.github.com/repos/$repository/releases?per_page=20"
    $release = $releases | Where-Object { -not $_.draft } | Select-Object -First 1
    if (-not $release) { throw 'No published release available.' }
    $Version = $release.tag_name
}
if ($Version -notmatch '^v\d+\.\d+(\.\d+)?(-[A-Za-z0-9.]+)?$') { throw 'Invalid release tag.' }
$release = Invoke-RestMethod -Uri "https://api.github.com/repos/$repository/releases/tags/$Version"
if ($release.tag_name -ne $Version -or $release.draft) { throw 'Published release identity mismatch.' }
if (-not $ReleaseRoot) { $ReleaseRoot = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'PhotonLab-Releases' }
$ReleaseRoot = [IO.Path]::GetFullPath($ReleaseRoot)
$destination = Join-Path $ReleaseRoot $Version
if (Test-Path -LiteralPath $destination) { throw "Release already exists: $destination. Nothing overwritten." }
$assetName = "PhotonLab-Acquisition-$Version.zip"
$asset = $release.assets | Where-Object name -eq $assetName | Select-Object -First 1
$checksum = $release.assets | Where-Object name -eq 'SHA256SUMS.txt' | Select-Object -First 1
if (-not $asset -or -not $checksum) { throw 'Release ZIP/checksum assets are missing. No unchecked source archive is substituted.' }
$prefix = "https://github.com/$repository/releases/download/$Version/"
if (-not $asset.browser_download_url.StartsWith($prefix) -or -not $checksum.browser_download_url.StartsWith($prefix)) { throw 'Unexpected release asset host/path.' }
$staging = Join-Path ([IO.Path]::GetTempPath()) ('PhotonLab-update-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $staging | Out-Null
$archive = Join-Path $staging 'release.zip'
$checksums = Join-Path $staging 'SHA256SUMS.txt'
Invoke-WebRequest -UseBasicParsing -Uri $asset.browser_download_url -OutFile $archive
Invoke-WebRequest -UseBasicParsing -Uri $checksum.browser_download_url -OutFile $checksums
$expected = $null
foreach ($line in (Get-Content -LiteralPath $checksums)) {
    if ($line -match '^([0-9A-Fa-f]{64})\s+\*?(.+)$' -and $Matches[2] -eq $assetName) { $expected = $Matches[1]; break }
}
$stream = [IO.File]::OpenRead($archive)
$hasher = [Security.Cryptography.SHA256]::Create()
try { $actual = [BitConverter]::ToString($hasher.ComputeHash($stream)).Replace('-', '') }
finally { $stream.Dispose(); $hasher.Dispose() }
if (-not $expected -or $actual -ne $expected) { throw 'Release checksum mismatch; nothing installed.' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$expanded = Join-Path $staging 'expanded'
$expandedAbsolute = [IO.Path]::GetFullPath($expanded).TrimEnd('\') + '\'
$zip = [IO.Compression.ZipFile]::OpenRead($archive)
try {
    foreach ($entry in $zip.Entries) {
        $resolved = [IO.Path]::GetFullPath((Join-Path $expanded $entry.FullName))
        if (-not $resolved.StartsWith($expandedAbsolute, [StringComparison]::OrdinalIgnoreCase)) { throw 'Archive entry escapes the staging directory.' }
    }
} finally { $zip.Dispose() }
[IO.Compression.ZipFile]::ExtractToDirectory($archive, $expanded)
$sources = @(Get-ChildItem -LiteralPath $expanded -Directory)
if ($sources.Count -ne 1 -or -not (Test-Path -LiteralPath (Join-Path $sources[0].FullName 'Acquisition\main.py'))) { throw 'Unexpected release layout.' }
$sourceAbsolute = [IO.Path]::GetFullPath($sources[0].FullName)
$targetAbsolute = [IO.Path]::GetFullPath($destination)
$releaseAbsolute = $ReleaseRoot.TrimEnd('\') + '\'
if (-not $sourceAbsolute.StartsWith($expandedAbsolute, [StringComparison]::OrdinalIgnoreCase) -or
    -not $targetAbsolute.StartsWith($releaseAbsolute, [StringComparison]::OrdinalIgnoreCase)) { throw 'Resolved installation paths escaped their intended roots.' }
New-Item -ItemType Directory -Path $ReleaseRoot -Force | Out-Null
[IO.Directory]::Move($sourceAbsolute, $targetAbsolute)
Write-Host "Verified release installed alongside previous versions: $destination"
Write-Host 'Run Acquisition\setup.bat, then Acquisition\launch.bat. Existing machine configuration is preserved.'
Write-Host 'Rollback: close this version and launch the retained previous version. No instrument operations are initiated.'
