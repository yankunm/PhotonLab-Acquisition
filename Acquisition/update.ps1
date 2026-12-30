param([string]$Version)
$ErrorActionPreference = 'Stop'
$repository = 'yankunm/PhotonLab-Acquisition'
if (-not $Version) {
    $releases = Invoke-RestMethod -Uri "https://api.github.com/repos/$repository/releases?per_page=20"
    $release = $releases | Where-Object { -not $_.draft } | Select-Object -First 1
    if (-not $release) { throw 'No published release available.' }
    $Version = $release.tag_name
}
if ($Version -notmatch '^v\d+\.\d+(\.\d+)?(-[A-Za-z0-9.]+)?$') { throw 'Invalid release tag.' }
$releaseRoot = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'PhotonLab-Releases'
$destination = Join-Path $releaseRoot $Version
if (Test-Path -LiteralPath $destination) { throw "Release already exists: $destination. Nothing overwritten." }
$staging = Join-Path ([IO.Path]::GetTempPath()) ('PhotonLab-update-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $staging | Out-Null
$archive = Join-Path $staging 'release.zip'
Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/$repository/archive/refs/tags/$Version.zip" -OutFile $archive
Expand-Archive -LiteralPath $archive -DestinationPath (Join-Path $staging 'expanded')
$source = Get-ChildItem -LiteralPath (Join-Path $staging 'expanded') -Directory | Select-Object -First 1
if (-not $source -or -not (Test-Path -LiteralPath (Join-Path $source.FullName 'Acquisition\main.py'))) {
    throw 'Download does not contain the expected acquisition software.'
}
New-Item -ItemType Directory -Path $releaseRoot -Force | Out-Null
$sourceAbsolute = [IO.Path]::GetFullPath($source.FullName)
$stagingAbsolute = [IO.Path]::GetFullPath($staging).TrimEnd('\') + '\'
$targetAbsolute = [IO.Path]::GetFullPath($destination)
$releaseAbsolute = [IO.Path]::GetFullPath($releaseRoot).TrimEnd('\') + '\'
if (-not $sourceAbsolute.StartsWith($stagingAbsolute, [StringComparison]::OrdinalIgnoreCase) -or
    -not $targetAbsolute.StartsWith($releaseAbsolute, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Resolved update paths are outside the intended release/staging folders.'
}
Move-Item -LiteralPath $source.FullName -Destination $destination
Write-Host "Installed alongside previous versions: $destination"
Write-Host 'Run Acquisition\setup.bat, then Acquisition\launch.bat. Existing local configuration is preserved.'
Write-Host 'Rollback: close this version and launch your previous version. No automatic instrument operations occur.'
# Leave the small download staging folder for diagnostics; do not recursively delete user paths.
