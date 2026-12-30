@echo off
setlocal
cd /d "%~dp0"

echo PhotonLab Acquisition Setup
echo ===========================

rem Repair or validate the release-local environment before considering shared ones.
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" doctor.py --quiet
    if not errorlevel 1 (
        echo Release-local dependencies verified. No environment modified.
        pause
        exit /b 0
    )
    goto install_local
)

if exist "%USERPROFILE%\photonlab-acquisition\Scripts\python.exe" (
    "%USERPROFILE%\photonlab-acquisition\Scripts\python.exe" doctor.py --quiet
    if not errorlevel 1 (
        echo Existing PhotonLab dependencies verified. No environment modified.
        pause
        exit /b 0
    )
)
if exist "%USERPROFILE%\miniconda3\envs\photonlab-acquisition\python.exe" (
    "%USERPROFILE%\miniconda3\envs\photonlab-acquisition\python.exe" doctor.py --quiet
    if not errorlevel 1 (
        echo Existing named conda environment verified. No environment modified.
        pause
        exit /b 0
    )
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

:install_local
".venv\Scripts\python.exe" -m pip install -r requirements-windows-lock.txt

if errorlevel 1 goto failed
".venv\Scripts\python.exe" doctor.py --quiet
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
