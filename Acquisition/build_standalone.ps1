param([Parameter(Mandatory=$true)][string]$BuildPython, [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $OutputDirectory) { throw 'Build output already exists; previous artifacts will not be overwritten.' }
New-Item -ItemType Directory -Path $OutputDirectory | Out-Null
$env:PYINSTALLER_CONFIG_DIR = Join-Path $OutputDirectory 'cache'
$arguments = @('-m','PyInstaller','--clean','--onedir','--name','PhotonLab-Acquisition-v0.6-dev',
    '--distpath',(Join-Path $OutputDirectory 'dist'),'--workpath',(Join-Path $OutputDirectory 'intermediate'),
    '--specpath',(Join-Path $OutputDirectory 'spec'))
# Conda-based Python requires an explicit libffi runtime in the frozen package.
$ffi = & $BuildPython -c "import sys; from pathlib import Path; p=Path(sys.base_prefix)/'Library/bin/ffi-8.dll'; print(str(p) if p.is_file() else '')"
if ($LASTEXITCODE -ne 0) { throw 'Build Python unavailable.' }
if ($ffi) { $arguments += @('--add-binary', ($ffi.Trim() + ';.')) }
$arguments += (Join-Path $PSScriptRoot 'main.py')
& $BuildPython @arguments
if ($LASTEXITCODE -ne 0) { throw 'Standalone build failed. Inspect the build log; no installer was published.' }
$executable = Join-Path $OutputDirectory 'dist\PhotonLab-Acquisition-v0.6-dev\PhotonLab-Acquisition-v0.6-dev.exe'
& $executable --self-test
if ($LASTEXITCODE -ne 0) { throw 'Frozen GUI startup verification failed.' }
Write-Host 'Frozen startup passed. Driver DLLs remain external. Review all third-party notices and bundled contents before redistribution.'
