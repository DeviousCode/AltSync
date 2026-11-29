@echo off
setlocal
cd /d "%~dp0"
set "ALTSYNC_SERVICE_ORIGIN=https://altsync-test.onionbox.workers.dev"
set "ALTSYNC_TEST_PROFILE=1"
if not exist ".venv-build\Scripts\pythonw.exe" (
  echo Run the local build setup before starting this developer test.
  exit /b 1
)
start "" ".venv-build\Scripts\pythonw.exe" "%~dp0companion.py"
