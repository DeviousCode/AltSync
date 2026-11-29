@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv-host\Scripts\python.exe" py -3.12 -m venv .venv-host
if errorlevel 1 goto fail
".venv-host\Scripts\python.exe" -m pip install -r requirements-host.txt
if errorlevel 1 goto fail
".venv-host\Scripts\python.exe" bot.py %*
pause
exit /b
:fail
echo Host setup failed. Install Python 3.12 on the host.
pause
exit /b 1
