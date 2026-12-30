param([string]$DesktopPath)
$ErrorActionPreference = 'Stop'
$desktop = if ($DesktopPath) { [IO.Path]::GetFullPath($DesktopPath) } else { [Environment]::GetFolderPath('Desktop') }
$path = Join-Path $desktop 'PhotonLab Acquisition v0.5-dev.lnk'
if (Test-Path -LiteralPath $path) { throw 'Versioned shortcut already exists; nothing overwritten.' }
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($path)
$shortcut.TargetPath = Join-Path $PSScriptRoot 'launch.bat'
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.Description = 'PhotonLab Acquisition development preview — physical laboratory validation required'
$shortcut.Save()
Write-Host "Created $path"
