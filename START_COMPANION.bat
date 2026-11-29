@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv-player\Scripts\python.exe" py -3.12 -m venv .venv-player
if errorlevel 1 goto fail
".venv-player\Scripts\python.exe" -m pip install -r requirements-companion.txt
if errorlevel 1 goto fail
start "" ".venv-player\Scripts\pythonw.exe" "%~dp0companion.py"
exit /b 0
:fail
echo Development launcher failed. Install Python 3.12 or use the compiled installer.
pause
exit /b 1
