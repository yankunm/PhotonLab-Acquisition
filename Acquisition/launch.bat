@echo off
setlocal
cd /d "%~dp0"

set "PYTHON=%USERPROFILE%\photonlab-acquisition\Scripts\python.exe"

if exist "%PYTHON%" goto launch

set "PYTHON=%~dp0.venv\Scripts\python.exe"

if exist "%PYTHON%" goto launch

echo PhotonLab Python environment not found.
echo Please run setup.bat first.
pause
exit /b 1

:launch
"%PYTHON%" main.py

if errorlevel 1 pause
