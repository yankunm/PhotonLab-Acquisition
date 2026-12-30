@echo off
setlocal
cd /d "%~dp0"

echo PhotonLab Acquisition Setup
echo ===========================

if exist "%USERPROFILE%\photonlab-acquisition\Scripts\python.exe" (
    echo Existing PhotonLab environment detected.
    echo No installation required.
    pause
    exit /b 0
)

if not exist ".venv\Scripts\python.exe" (
    py -3.9 -m venv .venv
    if errorlevel 1 (
        if exist "%USERPROFILE%\miniconda3\envs\photonlab-acquisition\python.exe" (
            "%USERPROFILE%\miniconda3\envs\photonlab-acquisition\python.exe" -m venv .venv
            if errorlevel 1 goto failed
        ) else (
            goto failed
        )
    )
)

".venv\Scripts\python.exe" -m pip install -r requirements.txt

if errorlevel 1 goto failed

echo Installation successful.
echo Double-click launch.bat to start PhotonLab.
pause
exit /b 0

:failed
echo Installation failed.
echo Ensure Python 3.9 is installed.
pause
exit /b 1
