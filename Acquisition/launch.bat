@echo off
setlocal
cd /d "%~dp0"

set "PHOTONLAB_PYTHON=%~dp0.venv\Scripts\python.exe"

if exist "%PHOTONLAB_PYTHON%" goto launch

set "PHOTONLAB_PYTHON=%USERPROFILE%\photonlab-acquisition\Scripts\python.exe"

if exist "%PHOTONLAB_PYTHON%" goto launch
set "PHOTONLAB_PYTHON=%USERPROFILE%\miniconda3\envs\photonlab-acquisition\python.exe"
if exist "%PHOTONLAB_PYTHON%" goto launch

echo PhotonLab Python environment not found.
echo Please run setup.bat first.
pause
exit /b 1

:launch
"%PHOTONLAB_PYTHON%" doctor.py --quiet
if errorlevel 1 (
    echo Dependency verification failed. Run setup.bat for this release.
    pause
    exit /b 1
)
"%PHOTONLAB_PYTHON%" main.py %*

if errorlevel 1 pause
